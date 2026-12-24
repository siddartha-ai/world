"""Typed models for the API responses the SDK returns.

They mirror the public API's OpenAPI schemas (a test checks every field here
against the published document). Models accept fields they do not know, so a
newer API that adds fields does not break an older SDK; unknown fields are kept
in ``model_extra``.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SeverityLevel = Literal["unknown", "minor", "moderate", "severe", "extreme"]


class Model(BaseModel):
    model_config = ConfigDict(extra="allow", frozen=True)


class CategoryRef(Model):
    slug: str
    name: str


class Severity(Model):
    level: SeverityLevel
    native: str | None = Field(description="The source's own severity value, e.g. a magnitude")
    unit: str | None


class CountryRef(Model):
    code: str = Field(description="ISO 3166-1 alpha-2")
    name: str | None
    method: str = Field(description="How the country was assigned")


class Point(Model):
    lat: float
    lon: float
    precision: str
    place_name: str | None


class Source(Model):
    slug: str
    name: str
    license: str
    attribution: str = Field(description="Show this text when you display the data")
    homepage_url: str | None
    terms_url: str | None
    source_type: str | None = None


class NewsArticle(Model):
    """The news article an event was coded from; ``Event.source_url`` links to it."""

    headline: str
    publisher: str | None = None


class Event(Model):
    """One event as it appears in lists (``EventSummary`` in the API)."""

    id: str
    title: str
    description: str | None
    category: CategoryRef
    subcategory: CategoryRef | None
    status: str
    occurred_at: datetime
    occurred_until: datetime | None
    published_at: datetime | None = None
    last_updated_at: datetime
    severity: Severity
    country: CountryRef | None
    location: Point | None
    source: Source | None
    source_url: str | None
    article: NewsArticle | None = None
    # True when the source gives only the day; ``occurred_at`` is then 00:00 UTC.
    occurred_on_day_only: bool = False


class EarthquakeDetails(Model):
    magnitude: float | None
    magnitude_type: str | None
    depth_km: float | None
    review_status: str | None
    tsunami_flag: bool | None
    felt_reports: int | None
    significance: int | None
    pager_alert: str | None
    mmi: float | None
    cdi: float | None = None


class EventDetail(Event):
    """One event with its locations, evidence and source records."""

    first_seen_at: datetime
    last_seen_at: datetime
    # Any: nested API objects kept as JSON; see the API reference for their fields.
    confidence: dict[str, Any] | None
    locations: list[dict[str, Any]]
    evidence: list[dict[str, Any]]
    source_records: list[dict[str, Any]]
    # The language of the report the source coded the event from (ADR-0039).
    original_language: dict[str, Any] | None = None
    # Videos embedded in the source article; not confirmed to show the event.
    article_videos: list[dict[str, Any]] = Field(default_factory=list)
    # What the seismic network reported; None for anything but a measured earthquake.
    earthquake: EarthquakeDetails | None = None


class Earthquake(Event):
    earthquake: EarthquakeDetails


class WeatherDetails(Model):
    forecast: bool = Field(description="True for model forecasts, which are not warnings")
    wmo_weather_code: int | None
    # Any: daily values keyed by variable name, as the source reports them.
    variables: dict[str, Any]


class WeatherEvent(Event):
    weather: WeatherDetails


class Country(Model):
    code: str = Field(description="ISO 3166-1 alpha-2")
    alpha3: str
    name: str


class ProviderHealth(Model):
    status: str
    last_attempt_at: datetime | None
    last_success_at: datetime | None
    last_failure_at: datetime | None
    consecutive_failures: int
    last_error_code: str | None
    last_error_message: str | None
    rate_limited_until: datetime | None


class ProviderAttribution(Model):
    text: str
    url: str | None
    license: str
    license_url: str | None


class Provider(Model):
    """A data source WorldNexus can ingest (``ProviderStatus`` in the API)."""

    slug: str
    name: str
    description: str
    publisher: str
    enabled: bool
    homepage_url: str
    terms_url: str
    attribution: ProviderAttribution
    health: ProviderHealth


class Liveness(Model):
    status: str
    version: str
    environment: str


class Readiness(Model):
    status: str
    # Any: one entry per dependency check (database, redis, ...).
    checks: dict[str, Any]


class Status(Model):
    """What ``WorldNexus.status()`` returns: liveness, readiness and data sources."""

    api_url: str
    liveness: Liveness
    readiness: Readiness
    providers: list[Provider]


class Page[T](Model):
    """One page of results. Pass ``next_cursor`` back as ``cursor`` for the next page."""

    items: list[T]
    next_cursor: str | None
    limit: int
    sources: list[Source] = Field(default_factory=list, description="Sources to credit")
    request_id: str | None = None
