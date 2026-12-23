"""US National Weather Service alerts: api.weather.gov (docs/data-sources/nws-alerts.md).

The API publishes one alert per message and group of zones, and a new one for every
update. The messages about one hazard share a VTEC event ("office KBOX, winter
storm, warning, number 12"), so one raw record holds all current messages of one
VTEC event, as published, and becomes one event. Alerts without VTEC stand alone.

Severity is the alert's own CAP severity, the scale the canonical levels come
from. Only ``Extreme`` alerts are read unless ``Severe`` ones are asked for: those
number in the hundreds on an ordinary winter day.

Many alerts name forecast zones and carry no shape. Their events then have no
location: a point is never guessed from a zone's name.
"""

import re
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, Final, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from worldnexus.modules.events.connectors._common import http_url_or_none, origin, record_key
from worldnexus.modules.events.schemas import CanonicalEvent
from worldnexus.modules.sources import (
    AccessModel,
    AccessPolicy,
    Attribution,
    BaseProvider,
    FetchWindow,
    NormalizationError,
    ProviderDomain,
    ProviderKind,
    ProviderMetadata,
    ProviderSettings,
    RateWindow,
    RawRecord,
    SourceType,
)

SLUG: Final = "nws-alerts"
ACTIVE_URL: Final = "https://api.weather.gov/alerts/active"
MAX_ALERTS: Final = 5_000
POLL_SECONDS: Final = 300

# /O.NEW.KILM.MA.W.0104.261223T2256Z-261223T2330Z/ (NWS Directive 10-1703)
_VTEC: Final = re.compile(
    r"/O\.(?P<action>[A-Z]{3})\.(?P<office>[A-Z]{4})\.(?P<phenomenon>[A-Z]{2})"
    r"\.(?P<significance>[A-Z])\.(?P<number>\d{4})\.\d{6}T\d{4}Z-\d{6}T\d{4}Z/"
)
# Cancelled, upgraded to (replaced by) another alert, or run out.
_ENDED: Final = frozenset({"CAN", "UPG", "EXP"})
# Tornado and severe thunderstorm watches are numbered nationally: every office
# they touch issues the same number, and it is one watch.
_NATIONAL: Final = frozenset({("TO", "A"), ("SV", "A")})

# VTEC phenomenon -> (category, subcategory). Anything else is plain "weather".
_WINTER: Final = ("weather", "winter-storm")
_CYCLONE: Final = ("weather", "tropical-cyclone")
_COLD: Final = ("weather", "extreme-cold")
_HEAT: Final = ("weather", "extreme-heat")
_FLOOD: Final = ("natural-disaster", "flood")
_PHENOMENA: Final[dict[str, tuple[str, str]]] = {
    "TO": ("weather", "tornado"),
    "SV": ("weather", "severe-thunderstorm"),
    "HU": _CYCLONE,
    "TR": _CYCLONE,
    "TY": _CYCLONE,
    "SS": _CYCLONE,  # storm surge
    "BZ": _WINTER,
    "WS": _WINTER,
    "LE": _WINTER,  # lake effect snow
    "IS": _WINTER,
    "SQ": _WINTER,
    "EC": _COLD,
    "WC": _COLD,
    "EH": _HEAT,
    "XH": _HEAT,
    "FF": _FLOOD,
    "FA": _FLOOD,
    "FL": _FLOOD,
    "CF": _FLOOD,
    "LS": _FLOOD,  # lakeshore flood
}
_SEVERITY_ORDER: Final = ("Unknown", "Minor", "Moderate", "Severe", "Extreme")

# First two letters of a zone code (UGC) -> ISO country. States are the US;
# marine areas (AM, GM, PZ, ...) belong to no country.
_TERRITORIES: Final = {"PR": "PR", "GU": "GU", "VI": "VI", "AS": "AS", "MP": "MP"}
_STATES: Final = re.compile(
    r"A[LKZR]|C[AOT]|D[CE]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|O[HKR]|PA|RI"
    r"|S[CD]|T[NX]|UT|V[AT]|W[AIVY]"
)
_TITLE_AREAS: Final = 2
_MAX_DESCRIPTION: Final = 15_000


class NwsAlertsSettings(ProviderSettings):
    # PROVIDER_NWS_ALERTS_INCLUDE_SEVERE: also read alerts of CAP severity "Severe"
    # (winter storm, flood and high wind warnings, ...).
    include_severe: bool = False


class _Collection(BaseModel):
    type: Literal["FeatureCollection"]
    # Any: features are validated one by one so a bad one is quarantined alone.
    features: list[dict[str, Any]] = Field(max_length=MAX_ALERTS)


class _KeyProperties(BaseModel):
    """Enough to key and date an alert; the rest is validated in normalize."""

    id: str = Field(min_length=1, max_length=400)
    sent: AwareDatetime
    parameters: dict[str, list[str]] = Field(default_factory=dict)

    @property
    def vtec(self) -> re.Match[str] | None:
        for code in self.parameters.get("VTEC", []):
            if match := _VTEC.fullmatch(code):
                return match
        return None


class _Key(BaseModel):
    id: str = Field(min_length=1, max_length=2048)
    properties: _KeyProperties


class _Properties(_KeyProperties):
    model_config = ConfigDict(extra="allow")  # keep fields we do not map

    areaDesc: str = Field(max_length=20_000)
    geocode: dict[str, list[str]] = Field(default_factory=dict)
    effective: AwareDatetime
    onset: AwareDatetime | None = None
    ends: AwareDatetime | None = None
    messageType: Literal["Alert", "Update"]
    severity: Literal["Unknown", "Minor", "Moderate", "Severe", "Extreme"]
    certainty: str = Field(max_length=32)
    urgency: str = Field(max_length=32)
    event: str = Field(min_length=1, max_length=200)
    senderName: str = Field(max_length=200)
    headline: str | None = Field(default=None, max_length=2_000)
    description: str | None = Field(default=None, max_length=50_000)
    instruction: str | None = Field(default=None, max_length=50_000)

    @property
    def ended(self) -> bool:
        vtec = self.vtec
        return vtec is not None and vtec["action"] in _ENDED

    @property
    def starts(self) -> datetime:
        return self.onset or self.effective

    @property
    def areas(self) -> list[str]:
        return [area.strip() for area in self.areaDesc.split(";") if area.strip()]


class _Feature(BaseModel):
    id: str = Field(min_length=1, max_length=2048)
    # Any: only a plain polygon is read; other shapes are kept in the raw record.
    geometry: dict[str, Any] | None = None
    properties: _Properties


class _Polygon(BaseModel):
    type: Literal["Polygon"]
    coordinates: list[list[tuple[float, float]]] = Field(min_length=1)


class _Record(BaseModel):
    alerts: list[_Feature] = Field(min_length=1)


class NwsAlertsProvider(BaseProvider[CanonicalEvent | None]):
    settings_model = NwsAlertsSettings
    metadata = ProviderMetadata(
        slug=SLUG,
        name="US National Weather Service alerts",
        description=(
            "Official warnings and watches for extreme weather in the United States, its "
            "territories and coastal waters."
        ),
        domain=ProviderDomain.EVENTS,
        publisher="National Weather Service (NOAA)",
        homepage_url="https://www.weather.gov/",
        documentation_url="https://www.weather.gov/documentation/services-web-api",
        terms_url="https://www.weather.gov/disclaimer",
        attribution=Attribution(
            text="Weather alerts: U.S. National Weather Service",
            url="https://www.weather.gov/",
            license="Public domain (U.S. Government work)",
            license_url="https://www.weather.gov/disclaimer",
        ),
        access=AccessPolicy(
            model=AccessModel.OPEN,
            rate_limits=(
                RateWindow(requests=10, period_seconds=60),
                RateWindow(requests=1_500, period_seconds=86_400),
            ),
            notes=(
                "No key; a User-Agent is required. The limit is not published but 'generous for "
                "typical use'. WorldNexus sends one request every 5 minutes."
            ),
        ),
        allowed_hosts=frozenset({"api.weather.gov"}),
        review_doc="docs/data-sources/nws-alerts.md",
        kind=ProviderKind.API,
        source_type=SourceType.OFFICIAL,
        poll_interval_seconds=POLL_SECONDS,
    )

    @property
    def severities(self) -> str:
        settings = self.config.settings
        severe = isinstance(settings, NwsAlertsSettings) and settings.include_severe
        return "Extreme,Severe" if severe else "Extreme"

    async def fetch(self, window: FetchWindow) -> list[RawRecord]:
        # Alerts in force now; a short one between two distant polls would be missed.
        self.covers_from(self.now() - timedelta(seconds=POLL_SECONDS))
        collection = await self.http.get_model(
            ACTIVE_URL,
            _Collection,
            params={
                "status": "actual",
                # Cancellations carry no hazard, and are all rated "Minor". An alert that is
                # withdrawn early leaves this list and keeps its announced end.
                "message_type": "alert,update",
                "severity": self.severities,
            },
            headers={"Accept": "application/geo+json"},
        )
        groups = self._group(collection.features)
        return [self._as_record(key, alerts) for key, alerts in groups.items()]

    def _group(self, features: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
        groups: dict[str, list[dict[str, Any]]] = {}
        for raw in features:
            properties = self.validate(_Key, raw).properties
            groups.setdefault(_key(properties), []).append(raw)
        for alerts in groups.values():
            # A stable order, so an unchanged alert stays an unchanged record.
            alerts.sort(key=lambda raw: str(raw["id"]))
        return groups

    def _as_record(self, key: str, alerts: list[dict[str, Any]]) -> RawRecord:
        parsed = [self.validate(_Key, raw).properties for raw in alerts]
        return RawRecord(
            external_id=key,
            payload={"alerts": alerts},
            source_url=http_url_or_none(str(alerts[0]["id"])),
            source_updated_at=max(alert.sent for alert in parsed),
        )

    def normalize(self, record: RawRecord) -> CanonicalEvent | None:
        features = _Record.model_validate(record.payload).alerts
        alerts = [feature.properties for feature in features]
        now = self.now()
        latest = max(alerts, key=lambda alert: alert.sent)
        current = [alert for alert in alerts if not alert.ended]
        starts = min(alert.starts for alert in alerts)
        ends = [alert.ends for alert in alerts]
        if current:
            until = None if None in ends else max(end for end in ends if end is not None)
        elif latest.sent < starts:
            return None  # withdrawn or replaced before it began
        else:
            until = min(latest.sent, now)
        if until is not None and until < starts:
            raise NormalizationError(self.slug, "the alert ends before it starts")

        vtec = latest.vtec
        category, subcategory = _PHENOMENA.get(vtec["phenomenon"] if vtec else "", ("weather", ""))
        areas = list(dict.fromkeys(area for alert in alerts for area in alert.areas))
        url = http_url_or_none(features[0].id)
        attributes: dict[str, Any] = {
            "alert_type": latest.event,
            "office": latest.senderName,
            "areas": areas[:100],
            "area_count": len(areas),
            "certainty": latest.certainty,
            "urgency": latest.urgency,
            "vtec_event": record.external_id if vtec else None,
            "source_updated_at": latest.sent.isoformat(),
            "cross_reference_ids": [f"nws:{record.external_id}"],
        }
        return CanonicalEvent.model_validate(
            {
                "title": f"{latest.event}: {_area_summary(areas)}"[:500],
                "description": _description(latest),
                "category": category,
                "subcategory": subcategory or None,
                "severity": {"level": max(alerts, key=_severity_rank).severity.lower()},
                "status": "active" if current else "resolved",
                "occurred_at": starts,
                "occurred_until": until,
                "first_seen_at": now,
                "last_updated_at": now,
                "location": _location(features, areas),
                "country_code": _country(alerts),
                "source_records": origin(self.slug, record.external_id),
                "evidence": [
                    {
                        "kind": "web_page",
                        "uri": str(url),
                        "title": (latest.headline or latest.event)[:500],
                        "publisher": "U.S. National Weather Service",
                        "from_record": record_key(self.slug, record.external_id),
                    }
                ]
                if url is not None
                else [],
                "attributes": {k: v for k, v in attributes.items() if v is not None},
            }
        )


def _key(alert: _KeyProperties) -> str:
    """One id per hazard: its VTEC event and year, or the alert's own id without VTEC."""
    vtec = alert.vtec
    if vtec is None:
        return alert.id
    kind = (vtec["phenomenon"], vtec["significance"])
    office = "US" if kind in _NATIONAL else vtec["office"]
    # Numbers restart every year and VTEC does not give the year. A hazard still in
    # force at New Year therefore gets a second record.
    return ".".join((office, *kind, vtec["number"], str(alert.sent.astimezone(UTC).year)))


def _severity_rank(alert: _Properties) -> int:
    return _SEVERITY_ORDER.index(alert.severity)


def _area_summary(areas: Sequence[str]) -> str:
    named = "; ".join(areas[:_TITLE_AREAS])
    more = len(areas) - _TITLE_AREAS
    if more <= 0:
        return named or "area not named"
    return f"{named} and {more} more {'area' if more == 1 else 'areas'}"


def _description(alert: _Properties) -> str:
    parts = [alert.headline, alert.description, alert.instruction]
    text = "\n\n".join(part.strip() for part in parts if part and part.strip())
    return text if len(text) <= _MAX_DESCRIPTION else f"{text[:_MAX_DESCRIPTION]}…"


def _country(alerts: Sequence[_Properties]) -> str | None:
    """The one country the alert's land zones are in, if it is one."""
    codes: set[str] = set()
    for alert in alerts:
        for zone in alert.geocode.get("UGC", []):
            prefix = zone[:2]
            if _STATES.fullmatch(prefix):
                codes.add("US")
            elif prefix in _TERRITORIES:
                codes.add(_TERRITORIES[prefix])
    return codes.pop() if len(codes) == 1 else None


def _location(features: Sequence[_Feature], areas: Sequence[str]) -> dict[str, Any] | None:
    """The middle of the first alert's polygon, or None when no alert has one."""
    for feature in features:
        if feature.geometry is None or feature.geometry.get("type") != "Polygon":
            continue
        ring = _Polygon.model_validate(feature.geometry).coordinates[0]
        lons = [lon for lon, _ in ring]
        if max(lons) - min(lons) > 180:
            continue  # crosses the 180th meridian: a plain average would be wrong
        lon, lat = _centroid(ring)
        return {
            "lat": round(lat, 4),
            "lon": round(lon, 4),
            "precision": "region",
            "place_name": areas[0][:300] if areas else None,
        }
    return None


def _centroid(ring: Sequence[tuple[float, float]]) -> tuple[float, float]:
    """Area centroid of a closed ring in degrees (fine at the size of a warning)."""
    # Relative to the first vertex, which keeps the products small and exact enough.
    lon_0, lat_0 = ring[0]
    twice_area = lon_sum = lat_sum = 0.0
    for (x_1, y_1), (x_2, y_2) in zip(ring, [*ring[1:], ring[0]], strict=True):
        a, b, c, d = x_1 - lon_0, y_1 - lat_0, x_2 - lon_0, y_2 - lat_0
        cross = a * d - c * b
        twice_area += cross
        lon_sum += (a + c) * cross
        lat_sum += (b + d) * cross
    if abs(twice_area) < 1e-12:  # a line or a point
        return (
            sum(lon for lon, _ in ring) / len(ring),
            sum(lat for _, lat in ring) / len(ring),
        )
    return lon_0 + lon_sum / (3 * twice_area), lat_0 + lat_sum / (3 * twice_area)


__all__ = ["NwsAlertsProvider", "NwsAlertsSettings"]
