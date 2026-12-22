"""USGS earthquakes: the real-time GeoJSON summary feeds (docs/data-sources/usgs-earthquakes.md).

One raw record per GeoJSON feature, stored as published. Features of type
``earthquake`` become ``natural-disaster/earthquake`` events; other seismic
event types (quarry blasts, explosions, ...) and features USGS marks
``deleted`` are stored but produce no event, and an event created earlier
from a now-deleted feature is retracted by the pipeline.

Severity comes only from the USGS PAGER alert level when USGS published one;
the magnitude is kept as the native value and never turned into a score.
"""

import re
from datetime import timedelta
from typing import Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from worldnexus.modules.events.connectors._common import (
    http_url_or_none,
    origin,
    quantize,
    record_key,
    utc_from_epoch_ms,
)
from worldnexus.modules.events.schemas import CanonicalEvent
from worldnexus.modules.sources import (
    AccessModel,
    AccessPolicy,
    Attribution,
    BaseProvider,
    FetchWindow,
    InvalidResponseError,
    NormalizationError,
    ProviderDomain,
    ProviderKind,
    ProviderMetadata,
    ProviderSettings,
    RateWindow,
    RawRecord,
    SourceType,
)

SLUG: Final = "usgs-earthquakes"
FEED_URL: Final = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/{feed}.geojson"
MAX_FEATURES: Final = 20_000  # all_month holds roughly 10,000

# The documented feeds: {significant, 4.5, 2.5, 1.0, all} x {hour, day, week, month}.
Feed = Literal[
    "significant_hour",
    "significant_day",
    "significant_week",
    "significant_month",
    "4.5_hour",
    "4.5_day",
    "4.5_week",
    "4.5_month",
    "2.5_hour",
    "2.5_day",
    "2.5_week",
    "2.5_month",
    "1.0_hour",
    "1.0_day",
    "1.0_week",
    "1.0_month",
    "all_hour",
    "all_day",
    "all_week",
    "all_month",
]

# How far back each feed reaches, by the last part of its name.
_FEED_PERIODS: Final = {
    "hour": timedelta(hours=1),
    "day": timedelta(days=1),
    "week": timedelta(days=7),
    "month": timedelta(days=30),
}

# USGS PAGER alert level -> canonical severity level (both are four-step scales
# of expected impact; PAGER is USGS's own statement of severity).
_PAGER_SEVERITY: Final = {
    "green": "minor",
    "yellow": "moderate",
    "orange": "severe",
    "red": "extreme",
}


class UsgsEarthquakesSettings(ProviderSettings):
    # PROVIDER_USGS_EARTHQUAKES_FEED. Covers a rolling window, so one poll
    # every few minutes sees every update (USGS refreshes feeds every minute).
    feed: Feed = "2.5_day"


# --- the documented response format (validated) -----------------------------------


class _FeedMetadata(BaseModel):
    generated: int
    status: int
    count: int = Field(ge=0)


class _Feature(BaseModel):
    """Envelope of one feature: enough to key it. Details are validated in normalize."""

    type: Literal["Feature"]
    id: str = Field(min_length=1, max_length=512)
    properties: dict[str, Any]


class _FeatureCollection(BaseModel):
    type: Literal["FeatureCollection"]
    metadata: _FeedMetadata
    # Any: features are validated one by one so a bad one is quarantined alone.
    features: list[dict[str, Any]] = Field(max_length=MAX_FEATURES)


class _Properties(BaseModel):
    model_config = ConfigDict(extra="allow")  # keep fields we do not map

    mag: float | None = Field(default=None, ge=-5, le=12)
    place: str | None = Field(default=None, max_length=300)
    time: int
    updated: int
    url: str | None = Field(default=None, max_length=2048)
    felt: int | None = Field(default=None, ge=0)
    cdi: float | None = Field(default=None, ge=0, le=12)
    mmi: float | None = Field(default=None, ge=0, le=12)
    alert: Literal["green", "yellow", "orange", "red"] | None = None
    status: str = Field(max_length=32)
    tsunami: Literal[0, 1] = 0
    sig: int | None = None
    net: str | None = Field(default=None, max_length=16)
    code: str | None = Field(default=None, max_length=64)
    ids: str | None = Field(default=None, max_length=2000)
    magType: str | None = Field(default=None, max_length=32)
    type: str = Field(max_length=64)
    title: str | None = Field(default=None, max_length=500)


class _Geometry(BaseModel):
    type: Literal["Point"]
    # [lon, lat, depth in km]
    coordinates: tuple[float, float, float | None]


class _FullFeature(BaseModel):
    id: str
    properties: _Properties
    geometry: _Geometry


class UsgsEarthquakesProvider(BaseProvider[CanonicalEvent | None]):
    settings_model = UsgsEarthquakesSettings
    metadata = ProviderMetadata(
        slug=SLUG,
        name="USGS earthquakes (real-time feeds)",
        description=(
            "Earthquakes worldwide from the U.S. Geological Survey Earthquake Hazards "
            "Program real-time GeoJSON summary feeds."
        ),
        domain=ProviderDomain.EVENTS,
        publisher="U.S. Geological Survey, Earthquake Hazards Program",
        homepage_url="https://earthquake.usgs.gov/earthquakes/",
        documentation_url="https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php",
        terms_url="https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
        attribution=Attribution(
            text="Earthquake data: U.S. Geological Survey",
            url="https://earthquake.usgs.gov/",
            license="Public domain (U.S. Government work)",
            license_url="https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
        ),
        access=AccessPolicy(
            model=AccessModel.OPEN,
            # USGS publishes no numeric limit; it answers 429 when one is exceeded and
            # caches feeds for 60 s, so polling faster returns nothing new.
            rate_limits=(
                RateWindow(requests=10, period_seconds=60),
                RateWindow(requests=1_500, period_seconds=86_400),
            ),
            notes=(
                "No key. No published numeric limit; 429 when exceeded. Feeds refresh every "
                "minute and are cached for 60 seconds. WorldNexus polls every 5 minutes."
            ),
        ),
        allowed_hosts=frozenset({"earthquake.usgs.gov"}),
        review_doc="docs/data-sources/usgs-earthquakes.md",
        kind=ProviderKind.FEED,
        source_type=SourceType.PRIMARY,
        poll_interval_seconds=300,
    )

    @property
    def feed(self) -> str:
        settings = self.config.settings
        return settings.feed if isinstance(settings, UsgsEarthquakesSettings) else "2.5_day"

    @property
    def feed_url(self) -> str:
        return FEED_URL.format(feed=self.feed)

    async def fetch(self, window: FetchWindow) -> list[RawRecord]:
        # The feeds cover a fixed rolling period; ``window`` does not narrow them.
        self.covers_from(self.now() - _FEED_PERIODS[self.feed.rsplit("_", 1)[1]])
        collection = await self.http.get_model(self.feed_url, _FeatureCollection)
        if collection.metadata.count != len(collection.features):
            raise InvalidResponseError(
                self.slug,
                f"feed metadata.count is {collection.metadata.count} but it lists "
                f"{len(collection.features)} features",
            )
        records: list[RawRecord] = []
        for raw in collection.features:
            feature = self.validate(_Feature, raw)
            properties = feature.properties
            time, updated = properties.get("time"), properties.get("updated")
            url = properties.get("url")
            records.append(
                RawRecord(
                    external_id=feature.id,
                    payload=raw,
                    source_url=http_url_or_none(url if isinstance(url, str) else None),
                    published_at=utc_from_epoch_ms(time) if isinstance(time, int) else None,
                    source_updated_at=(
                        utc_from_epoch_ms(updated) if isinstance(updated, int) else None
                    ),
                )
            )
        return records

    def normalize(self, record: RawRecord) -> CanonicalEvent | None:
        feature = _FullFeature.model_validate(record.payload)
        props = feature.properties
        if props.status == "deleted" or props.type != "earthquake":
            return None  # stored, but describes no earthquake (or was withdrawn)
        lon, lat, depth_km = feature.geometry.coordinates
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise NormalizationError(self.slug, "coordinates are outside WGS 84 bounds")

        now = self.now()
        occurred_at = utc_from_epoch_ms(props.time)
        updated_at = utc_from_epoch_ms(props.updated)
        title = props.title or (
            f"M {props.mag} earthquake" if props.mag is not None else "Earthquake"
        )
        severity: dict[str, Any] = {}
        if props.alert is not None:
            severity["level"] = _PAGER_SEVERITY[props.alert]
        if props.mag is not None:
            severity["native_value"] = quantize(props.mag, 2)
            if props.magType:
                severity["native_unit"] = props.magType
        url = http_url_or_none(props.url)
        evidence = (
            [
                {
                    "kind": "web_page",
                    "uri": str(url),
                    "title": props.title,
                    "publisher": "U.S. Geological Survey",
                    "from_record": record_key(self.slug, record.external_id),
                }
            ]
            if url is not None
            else []
        )
        attributes: dict[str, Any] = {
            "magnitude": props.mag,
            "magnitude_type": props.magType,
            "depth_km": depth_km,
            "review_status": props.status,
            "tsunami_flag": bool(props.tsunami),
            "significance": props.sig,
            "felt_reports": props.felt,
            "cdi": props.cdi,
            "mmi": props.mmi,
            "pager_alert": props.alert,
            "network": props.net,
            "source_updated_at": updated_at.isoformat(),
            # Every network's id for this earthquake ("usgs:<id>"), so reports of it from
            # another record can be matched (ADR-0021).
            "cross_reference_ids": _cross_reference_ids(record.external_id, props.ids) or None,
        }
        return CanonicalEvent.model_validate(
            {
                "title": title,
                "category": "natural-disaster",
                "subcategory": "earthquake",
                "severity": severity,
                "status": "active",
                "occurred_at": occurred_at,
                "first_seen_at": now,
                # >= first_seen_at by definition; USGS's own "updated" is in attributes
                # and in the raw record's source_updated_at.
                "last_updated_at": max(now, updated_at),
                "location": {
                    "lat": lat,
                    "lon": lon,
                    "precision": "exact",
                    "place_name": props.place,
                    # Depth below the surface, as metres relative to sea level.
                    "elevation_m": quantize(-depth_km * 1000, 2) if depth_km is not None else None,
                },
                "source_records": origin(self.slug, record.external_id),
                "evidence": evidence,
                "attributes": {k: v for k, v in attributes.items() if v is not None},
            }
        )


def _cross_reference_ids(external_id: str, ids: str | None) -> list[str]:
    """USGS's comma-separated ``ids`` (",ci1,us2,") plus the record's own id, namespaced."""
    found = {external_id, *(part.strip() for part in (ids or "").split(","))}
    return sorted(
        f"usgs:{value}" for value in found if re.fullmatch(r"[A-Za-z0-9._-]{1,128}", value)
    )[:50]


__all__ = ["UsgsEarthquakesProvider", "UsgsEarthquakesSettings"]
