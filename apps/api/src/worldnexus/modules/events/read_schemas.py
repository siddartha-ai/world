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


class EventSummary(BaseModel):
    """An event as listed: enough to show, filter and link to it."""

    id: str
    title: str
    description: str | None = Field(description="At most 280 characters; see the detail endpoint")
    category: CategoryRef
    subcategory: CategoryRef | None
    status: EventStatus
    occurred_at: datetime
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


class EventDetail(EventSummary):
    """One event with everything stored about it."""

    description: str | None = Field(description="The full description")
    first_seen_at: datetime
    last_seen_at: datetime
    confidence: ConfidenceOut | None
    locations: list[LocationOut]
    evidence: list[EventEvidenceOut]
    source_records: list[SourceRecordOut]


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
        "fetched) or unknown (a source records no fetch windows)"
    )


class CoverageWindow(BaseModel):
    start: datetime
    end: datetime


class SourceCoverageOut(BaseModel):
    slug: str
    name: str
    windows: list[CoverageWindow] = Field(description="Merged fetch windows inside the period")
    windowless: bool = Field(description="Some runs recorded no window; coverage unknown")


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
