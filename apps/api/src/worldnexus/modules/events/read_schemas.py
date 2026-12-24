"""Events read API DTOs: what the UI and API clients receive (ADR-0008).

Every item that carries source data names its source and attribution. Values
derived by WorldNexus (enrichment) are labelled with how they were derived.
"""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from worldnexus.modules.events.models import (
    CountryMethod,
    EventSourceRole,
    EventStatus,
    EvidenceKind,
    LocationPrecision,
    LocationRole,
    SeverityLevel,
)

SortOrder = Literal["newest", "oldest"]


class CategoryRef(BaseModel):
    slug: str
    name: str


class CategoryOut(BaseModel):
    """A taxonomy category; subcategories are listed under their parent."""

    slug: str
    name: str
    description: str | None
    subcategories: list[CategoryRef]


class SeverityOut(BaseModel):
    level: SeverityLevel
    native: Decimal | None = Field(description="The source's own measure, e.g. a magnitude")
    unit: str | None = Field(description="Unit of `native`, e.g. 'Mw'")


class CountryRefOut(BaseModel):
    code: str = Field(description="ISO 3166-1 alpha-2")
    name: str | None
    method: CountryMethod = Field(
        description="How the country is known: `source` when the provider states it, "
        "otherwise the enrichment rule that derived it (ADR-0021)"
    )


class PointOut(BaseModel):
    lat: float
    lon: float
    precision: LocationPrecision
    place_name: str | None


class SourceOut(BaseModel):
    """Who published the data, and on what terms. Show `attribution` with the data."""

    slug: str
    name: str
    license: str
    attribution: str
    homepage_url: str | None
    terms_url: str | None
    source_type: str = Field(
        default="unknown",
        description="primary (the authority that measures it), official, news, aggregator "
        "(re-publishes others' reports) or unknown (ADR-0027)",
    )


class NewsArticleOut(BaseModel):
    """The news article the source coded the event from; `source_url` links to it. The
    publisher's words, not WorldNexus's: the event's `title` is the source's own coding
    of the article and can be wrong about it."""

    headline: str = Field(description="The article's title as the publisher wrote it")
    publisher: str | None = Field(description="The site it was published on, e.g. 'voanews.com'")


class EventSummary(BaseModel):
    """An event as listed: enough to show, filter and link to it."""

    id: str
    title: str
    description: str | None = Field(description="At most 280 characters; see the detail endpoint")
    category: CategoryRef
    subcategory: CategoryRef | None
    status: EventStatus
    occurred_at: datetime
    occurred_on_day_only: bool = Field(
        default=False,
        description="True when the source gives only the day: `occurred_at` is then that day's "
        "00:00 UTC, not a time the event happened",
    )
    occurred_until: datetime | None
    last_updated_at: datetime
    severity: SeverityOut
    country: CountryRefOut | None
    location: PointOut | None = Field(description="The primary point, where the globe draws it")
    source: SourceOut | None = Field(description="The source of the record that created the event")
    source_url: str | None = Field(description="The original record's page at the source")
    published_at: datetime | None = Field(
        default=None,
        description="When the source published the record that created the event (not when "
        "the event occurred); null if the source gives no publication time",
    )
    article: NewsArticleOut | None = Field(
        default=None,
        description="The headline and publisher of the news article the event was coded from; "
        "null for events that do not come from news or whose source lists no headline",
    )


class PageInfo(BaseModel):
    next_cursor: str | None = Field(
        description="Pass as `cursor` to get the next page; null on the last page"
    )
    limit: int


class EventPage(BaseModel):
    items: list[EventSummary]
    page: PageInfo


class PointProperties(BaseModel):
    id: str
    title: str
    category: str = Field(description="Top-level category slug")
    subcategory: str | None
    severity: SeverityLevel
    occurred_at: datetime
    place_name: str | None
    precision: LocationPrecision


class PointGeometry(BaseModel):
    type: Literal["Point"] = "Point"
    coordinates: tuple[float, float] = Field(description="[lon, lat], WGS 84 (RFC 7946)")


class PointFeature(BaseModel):
    type: Literal["Feature"] = "Feature"
    id: str
    geometry: PointGeometry
    properties: PointProperties


class PointCollection(BaseModel):
    """GeoJSON FeatureCollection of event primary points, newest first."""

    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[PointFeature]
    total: int = Field(description="Events matching the filters that have a usable point")
    truncated: bool = Field(description="True when `total` exceeds the returned features")
    sources: list[SourceOut] = Field(description="Sources of the returned events, for attribution")


class LocationOut(PointOut):
    role: LocationRole
    is_primary: bool
    elevation_m: Decimal | None
    country_code: str | None


class EventEvidenceOut(BaseModel):
    kind: EvidenceKind
    uri: str
    title: str | None
    publisher: str | None
    retrieved_at: datetime | None


class SourceRecordOut(BaseModel):
    """A stored source record that reports the event (its original, unmodified data)."""

    role: EventSourceRole
    external_id: str
    source_url: str | None
    published_at: datetime | None
    source_updated_at: datetime | None
    fetched_at: datetime
    source: SourceOut


class ConfidenceOut(BaseModel):
    score: Decimal
    level: str
    method: str
    rationale: str | None
    model_name: str | None
    assessed_at: datetime


class OriginalLanguageOut(BaseModel):
    """The language of the report the source coded the event from, when the source says
    so (GDELT Translingual, ADR-0039). The source's own translation, not WorldNexus's."""

    language: str = Field(description="BCP 47 tag, e.g. 'es'")
    language_name: str | None
    translated_by: str | None = Field(
        description="Who machine-translated the report before WorldNexus received it,"
        " e.g. 'GDELT GT-SPA 1.0'"
    )


VideoPlatform = Literal["YouTube", "Dailymotion", "Vimeo"]


class VideoLinkOut(BaseModel):
    """A video embedded in the news article the source coded the event from. The article
    chose it; it may cover a wider or different subject and is not evidence for the event."""

    platform: VideoPlatform
    url: str = Field(description="The video's public page on the platform")


class EarthquakeDetails(BaseModel):
    """Values the seismic network reported; null when it gave none."""

    magnitude: float | None
    magnitude_type: str | None = Field(description="e.g. `mww`, `ml`")
    depth_km: float | None
    review_status: str | None = Field(description="`automatic` or `reviewed` (USGS)")
    tsunami_flag: bool | None = Field(
        description="The network's tsunami flag: a large ocean event, not a tsunami warning"
    )
    felt_reports: int | None = Field(
        description='Reports people sent to USGS\'s "Did You Feel It?"; null when there are none'
    )
    significance: int | None
    pager_alert: str | None = Field(description="USGS PAGER alert level, if issued")
    mmi: float | None = Field(description="Maximum estimated instrumental intensity")
    cdi: float | None = Field(
        default=None, description='Maximum intensity people reported ("Did You Feel It?")'
    )


class EventDetail(EventSummary):
    """One event with everything stored about it."""

    description: str | None = Field(description="The full description")
    first_seen_at: datetime
    last_seen_at: datetime
    confidence: ConfidenceOut | None
    locations: list[LocationOut]
    evidence: list[EventEvidenceOut]
    source_records: list[SourceRecordOut]
    original_language: OriginalLanguageOut | None = Field(
        description="Set when the source reports the event from a non-English report"
    )
    article_videos: list[VideoLinkOut] = Field(
        description="Videos embedded in the news article the event was coded from, as listed "
        "by the source (GDELT); usually empty. Not confirmed to show the event"
    )
    earthquake: EarthquakeDetails | None = Field(
        default=None,
        description="What the seismic network reported; null for events that are not "
        "earthquakes or whose source gives no measurements",
    )


# --- timeline and replay (ADR-0033) -------------------------------------------------

Coverage = Literal["covered", "partial", "not_covered", "unknown"]


class TimelineBucket(BaseModel):
    start: datetime
    end: datetime
    total: int
    by_category: dict[str, int] = Field(description="Top-level category slug -> events")
    coverage: Coverage = Field(
        description="Whether connected sources were polled for this period: covered (all of "
        "it), partial, not_covered (no source was asked, so missing events may not have been "
        "fetched) or unknown (a source was read then without recording a fetch window)"
    )


class CoverageWindow(BaseModel):
    start: datetime
    end: datetime


class SourceCoverageOut(BaseModel):
    slug: str
    name: str
    windows: list[CoverageWindow] = Field(description="Merged fetch windows inside the period")
    windowless: bool = Field(
        description="Some runs recorded no window; coverage up to them is unknown"
    )


class CategoryTotal(BaseModel):
    category: str
    events: int


class EventTimeline(BaseModel):
    """Event counts per time bucket by occurrence time, with ingestion coverage."""

    start: datetime
    end: datetime
    bucket_seconds: int
    total: int
    by_category: list[CategoryTotal]
    buckets: list[TimelineBucket]
    earliest_event_at: datetime | None = Field(
        description="Earliest occurrence time of any event matching the filters (any period)"
    )
    latest_event_at: datetime | None
    sources: list[SourceCoverageOut]


# --- dashboard stats ---------------------------------------------------------------


class StatsWindow(BaseModel):
    start: datetime = Field(description="Counted events occurred at or after this time")
    end: datetime = Field(description="… and before this time")


class EventCategoryCount(BaseModel):
    slug: str
    name: str
    count: int


class SourceCount(BaseModel):
    source: SourceOut
    count: int = Field(description="Events in the window first reported by this source")
    last_seen_at: datetime = Field(
        description="Latest time one of those events was seen in this source's data"
    )


class StatsTimelineBucket(BaseModel):
    start: datetime
    count: int


class StatsTimeline(BaseModel):
    bucket_seconds: int
    buckets: list[StatsTimelineBucket] = Field(
        description="Consecutive buckets covering the window, empty ones included"
    )


class EventStats(BaseModel):
    """Counts over stored events for the dashboard. Every number is a database
    count; nothing is estimated or extrapolated."""

    as_of: datetime
    window: StatsWindow
    events_detected: int = Field(description="Events in the window matching the filters")
    earthquakes: int = Field(description="Of those, events in the `earthquake` subcategory")
    active_weather_alerts: int = Field(
        description="Active `weather` events whose period has not ended at `as_of`, "
        "matching the filters other than the time window (forecasts included)"
    )
    countries_represented: int = Field(
        description="Distinct countries among events in the window, as resolved by enrichment"
    )
    by_category: list[EventCategoryCount]
    by_source: list[SourceCount]
    timeline: StatsTimeline


class RelatedEvents(BaseModel):
    """Other reports grouped with an event as the same real-world event (ADR-0021).

    Grouping is deterministic deduplication, not AI; each report stays its own
    event with its own source."""

    cluster_id: str | None = Field(description="The group, or null if the event is ungrouped")
    report_count: int = Field(description="Reports in the group, this event included")
    items: list[EventSummary] = Field(description="The other reports, newest first")
