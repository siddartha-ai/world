"""GDACS disaster alerts: the public RSS feed (docs/data-sources/gdacs-alerts.md).

One raw record per feed item, keyed by GDACS's own event id (``TC1001357``): the
item's fields as published, without its links to maps and reports. Tropical
cyclones, floods, droughts, forest fires, volcanoes and tsunamis become events.
Earthquakes are stored but produce none: the USGS connector has every one of them,
with a better place and time, and each would be counted twice.

Severity is GDACS's alert level, which is its own estimate of the humanitarian
impact. The measurement behind it (wind speed, burnt or affected area) is kept as the
native value.
"""

from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Annotated, Any, Final, Literal

# Entity tricks need a document type declaration, and a feed with one is refused
# before it is parsed; expat makes no network requests.
from xml.etree import ElementTree  # nosec B405

from pydantic import AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field

from worldnexus.modules.events.connectors._common import (
    http_url_or_none,
    origin,
    quantize,
    record_key,
)
from worldnexus.modules.events.schemas import CanonicalEvent
from worldnexus.modules.geo import normalize_country
from worldnexus.modules.sources import (
    AccessModel,
    AccessPolicy,
    Attribution,
    BaseProvider,
    FetchWindow,
    InvalidResponseError,
    ProviderDomain,
    ProviderKind,
    ProviderMetadata,
    RateWindow,
    RawRecord,
    SourceType,
)

SLUG: Final = "gdacs-alerts"
FEED_URL: Final = "https://www.gdacs.org/xml/rss.xml"
MAX_ITEMS: Final = 5_000  # 234 in December 2026
_TITLE_COUNTRIES: Final = 3

_GDACS: Final = "{http://www.gdacs.org}"
_GEO: Final = "{http://www.w3.org/2003/01/geo/wgs84_pos#}"
# The item's fields that are stored; the rest are links to maps, icons and reports.
_PLAIN_FIELDS: Final = ("title", "description", "link", "pubDate", "guid")
_GDACS_FIELDS: Final = (
    "temporary",
    "dateadded",
    "datemodified",
    "iscurrent",
    "fromdate",
    "todate",
    "version",
    "eventtype",
    "alertlevel",
    "alertscore",
    "episodealertlevel",
    "eventname",
    "eventid",
    "episodeid",
    "iso3",
    "country",
    "glide",
)
_MEASURED_FIELDS: Final = ("severity", "population", "vulnerability")

# GDACS event type -> (category, subcategory, what the title calls it). Not "EQ":
# see the module's description.
_TYPES: Final = {
    "TC": ("weather", "tropical-cyclone", "Tropical cyclone"),
    "FL": ("natural-disaster", "flood", "Flood"),
    "DR": ("natural-disaster", "drought", "Drought"),
    "WF": ("natural-disaster", "wildfire", "Forest fire"),
    "VO": ("natural-disaster", "volcanic-eruption", "Volcanic eruption"),
    "TS": ("natural-disaster", "tsunami", "Tsunami"),
}
# Green: low impact. Orange: international help may be needed. Red: likely needed.
# The same reading as USGS PAGER's colours (usgs_earthquakes.py).
_ALERT_SEVERITY: Final = {"Green": "minor", "Orange": "severe", "Red": "extreme"}


def _rfc_822(value: object) -> object:
    return parsedate_to_datetime(value) if isinstance(value, str) and value else value


RssDate = Annotated[AwareDatetime, BeforeValidator(_rfc_822)]


class _Key(BaseModel):
    """Enough to key and date an item; the rest is validated in normalize."""

    guid: str = Field(pattern=r"^[A-Z]{2}\d{1,18}$")
    datemodified: RssDate


class _Measured(BaseModel):
    value: float = Field(allow_inf_nan=False)
    unit: str = Field(default="", max_length=32)
    text: str = Field(default="", max_length=1_000)


class _Item(_Key):
    model_config = ConfigDict(extra="allow")  # keep fields we do not map

    title: str = Field(min_length=1, max_length=1_000)
    description: str = Field(default="", max_length=10_000)
    link: str = Field(default="", max_length=2048)
    eventtype: str = Field(max_length=8)
    alertlevel: Literal["Green", "Orange", "Red"]
    iscurrent: bool
    temporary: bool = False
    fromdate: RssDate
    todate: RssDate
    eventname: str = Field(default="", max_length=200)
    country: str = Field(default="", max_length=2_000)
    iso3: str = Field(default="", max_length=200)
    glide: str = Field(default="", max_length=100)
    lat: float = Field(ge=-90, le=90)
    long: float = Field(ge=-180, le=180)
    severity: _Measured | None = None
    population: _Measured | None = None

    @property
    def countries(self) -> list[str]:
        return [name.strip() for name in self.country.split(",") if name.strip()]


class GdacsAlertsProvider(BaseProvider[CanonicalEvent | None]):
    metadata = ProviderMetadata(
        slug=SLUG,
        name="GDACS disaster alerts",
        description=(
            "Tropical cyclones, floods, droughts, forest fires and volcanoes worldwide, with an "
            "estimate of their humanitarian impact."
        ),
        domain=ProviderDomain.EVENTS,
        publisher="Global Disaster Alert and Coordination System (UN and European Commission)",
        homepage_url="https://www.gdacs.org/",
        documentation_url="https://www.gdacs.org/feed_reference.aspx",
        terms_url="https://www.gdacs.org/About/termofuse.aspx",
        attribution=Attribution(
            text="Disaster alerts: GDACS, © European Union",
            url="https://www.gdacs.org/",
            license="CC BY 4.0",
            license_url="https://creativecommons.org/licenses/by/4.0/",
        ),
        access=AccessPolicy(
            model=AccessModel.OPEN,
            rate_limits=(
                RateWindow(requests=5, period_seconds=60),
                RateWindow(requests=300, period_seconds=86_400),
            ),
            notes=(
                "No key. No published limit; the feed is one request of under 1 MB. "
                "WorldNexus polls every 10 minutes."
            ),
        ),
        allowed_hosts=frozenset({"www.gdacs.org"}),
        review_doc="docs/data-sources/gdacs-alerts.md",
        kind=ProviderKind.FEED,
        source_type=SourceType.OFFICIAL,
        poll_interval_seconds=600,
    )

    async def fetch(self, window: FetchWindow) -> list[RawRecord]:
        # The feed lists what GDACS currently follows and does not say how far back it
        # is complete, so nothing before this poll's own window is claimed.
        self.covers_from(window.start or self.now())
        response = await self.http.request("GET", FEED_URL)
        records: list[RawRecord] = []
        for fields in self._items(response.content):
            key = self.validate(_Key, fields)
            records.append(
                RawRecord(
                    external_id=key.guid,
                    payload=fields,
                    source_url=http_url_or_none(str(fields.get("link", ""))),
                    source_updated_at=key.datemodified,
                )
            )
        return records

    def _items(self, content: bytes) -> list[dict[str, Any]]:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise InvalidResponseError(self.slug, "the feed is not UTF-8") from exc
        if "<!DOCTYPE" in text or "<!ENTITY" in text:
            raise InvalidResponseError(self.slug, "the feed declares a document type")
        try:
            root = ElementTree.fromstring(text)  # noqa: S314  # nosec B314
        except ElementTree.ParseError as exc:
            raise InvalidResponseError(self.slug, "the feed is not valid XML") from exc
        channel = root.find("channel")
        if root.tag != "rss" or channel is None:
            raise InvalidResponseError(self.slug, "the feed is not RSS")
        items = channel.findall("item")
        if len(items) > MAX_ITEMS:
            raise InvalidResponseError(self.slug, f"the feed lists {len(items)} items")
        return [_fields(item) for item in items]

    def normalize(self, record: RawRecord) -> CanonicalEvent | None:
        item = _Item.model_validate(record.payload)
        if item.eventtype not in _TYPES:
            return None  # stored: an earthquake, or a type we cannot describe
        category, subcategory, kind = _TYPES[item.eventtype]
        now = self.now()

        severity: dict[str, Any] = {"level": _ALERT_SEVERITY[item.alertlevel]}
        if item.severity is not None and item.severity.unit:
            severity["native_value"] = quantize(item.severity.value, 2)
            severity["native_unit"] = item.severity.unit

        # Ongoing droughts are listed as "not current" too, so for them it says nothing.
        ended = item.eventtype != "DR" and not item.iscurrent
        # ``iso3`` names only the first of several countries, which would be misleading.
        countries = item.countries
        country = normalize_country(item.iso3) if item.iso3 and len(countries) <= 1 else None
        url = http_url_or_none(item.link)
        attributes: dict[str, Any] = {
            "gdacs_alert_level": item.alertlevel,
            "gdacs_event_type": item.eventtype,
            "event_name": item.eventname or None,
            "countries": countries or None,
            "measured": (item.severity.text or None) if item.severity else None,
            "affected_population": (item.population.text or None) if item.population else None,
            # Until when GDACS has data; not an end unless GDACS says that it ended.
            "last_observed_at": item.todate.isoformat(),
            "glide": item.glide or None,
            "temporary": item.temporary or None,
            "occurred_at_precision": None if item.eventtype == "TC" else "day",
            "cross_reference_ids": [
                f"gdacs:{item.guid}",
                *([f"glide:{item.glide}"] if item.glide else []),
            ],
        }
        return CanonicalEvent.model_validate(
            {
                "title": _title(kind, item),
                "description": _description(item),
                "category": category,
                "subcategory": subcategory,
                "severity": severity,
                "status": "resolved" if ended else "active",
                "occurred_at": item.fromdate,
                "occurred_until": _end(item, now) if ended else None,
                "first_seen_at": now,
                "last_updated_at": now,
                "location": {
                    "lat": item.lat,
                    "lon": item.long,
                    # The middle of the area: a few kilometres for a fire, far more for
                    # a storm, a flood or a drought.
                    "precision": "city" if item.eventtype in {"WF", "VO"} else "region",
                    "place_name": _places(countries) or None,
                },
                "country_code": country.alpha2 if country else None,
                "source_records": origin(self.slug, record.external_id),
                "evidence": [
                    {
                        "kind": "web_page",
                        "uri": str(url),
                        "title": item.title[:500],
                        "publisher": "GDACS",
                        "from_record": record_key(self.slug, record.external_id),
                    }
                ]
                if url is not None
                else [],
                "attributes": {k: v for k, v in attributes.items() if v is not None},
            }
        )


def _fields(item: ElementTree.Element) -> dict[str, Any]:
    """The stored fields of one item, as text; absent and empty elements are left out."""
    fields: dict[str, Any] = {}
    for prefix, names in (("", _PLAIN_FIELDS), (_GDACS, _GDACS_FIELDS)):
        for name in names:
            if text := (item.findtext(f"{prefix}{name}") or "").strip():
                fields[name] = text
    for name in ("lat", "long"):
        if text := (item.findtext(f"{_GEO}Point/{_GEO}{name}") or "").strip():
            fields[name] = text
    for name in _MEASURED_FIELDS:
        element = item.find(f"{_GDACS}{name}")
        if element is not None and element.get("value"):
            fields[name] = {**element.attrib, "text": (element.text or "").strip()}
    return fields


def _title(kind: str, item: _Item) -> str:
    named = f" {item.eventname}" if item.eventname and item.eventtype in {"TC", "VO"} else ""
    where = f" in {_places(item.countries)}" if item.countries else ""
    size = ""
    if item.eventtype == "WF" and item.severity is not None and item.severity.unit == "ha":
        # A country often has several fires at once; their size tells them apart.
        size = f" ({item.severity.value:,.0f} ha)"
    return f"{kind}{named}{where}{size}"


def _places(countries: list[str]) -> str:
    if len(countries) <= _TITLE_COUNTRIES:
        return ", ".join(countries)
    more = len(countries) - _TITLE_COUNTRIES
    return f"{', '.join(countries[:_TITLE_COUNTRIES])} and {more} more"


def _description(item: _Item) -> str:
    parts = [item.description, f"GDACS alert level: {item.alertlevel}."]
    if item.severity is not None and item.severity.unit and item.severity.text:
        parts.append(f"Measured: {item.severity.text}.")
    if item.temporary:
        parts.append("GDACS marks this entry as temporary.")
    return "\n\n".join(part for part in parts if part)


def _end(item: _Item, now: datetime) -> datetime:
    return min(max(item.todate, item.fromdate), max(now, item.fromdate))


__all__ = ["GdacsAlertsProvider"]
