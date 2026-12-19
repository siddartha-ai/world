"""Response models for the domain feeds and event sources (ADR-0034).

Feeds are event lists narrowed to one kind of data, with the source-specific
values a client of that kind needs. Every page lists the sources of its items:
show their `attribution` with the data.
"""

from pydantic import BaseModel, Field

from worldnexus.modules.events.read_schemas import (
    EventEvidenceOut,
    EventSummary,
    PageInfo,
    SourceOut,
    SourceRecordOut,
)


class EarthquakeDetails(BaseModel):
    """Values the seismic network reported; null when it gave none."""

    magnitude: float | None
    magnitude_type: str | None = Field(description="e.g. `mww`, `ml`")
    depth_km: float | None
    review_status: str | None = Field(description="`automatic` or `reviewed` (USGS)")
    tsunami_flag: bool | None = Field(
        description="The network's tsunami flag: a large ocean event, not a tsunami warning"
    )
    felt_reports: int | None
    significance: int | None
    pager_alert: str | None = Field(description="USGS PAGER alert level, if issued")
    mmi: float | None = Field(description="Maximum estimated instrumental intensity")


class Earthquake(EventSummary):
    earthquake: EarthquakeDetails


class EarthquakePage(BaseModel):
    items: list[Earthquake]
    page: PageInfo
    sources: list[SourceOut] = Field(description="Sources of the returned items")


class MeasuredValue(BaseModel):
    value: float
    unit: str | None


class WeatherDetails(BaseModel):
    forecast: bool = Field(
        description="True for model forecasts (Open-Meteo): not observations or warnings"
    )
    wmo_weather_code: int | None
    variables: dict[str, MeasuredValue] = Field(
        description="Daily values the source reported, by variable name"
    )


class WeatherEvent(EventSummary):
    weather: WeatherDetails


class WeatherPage(BaseModel):
    items: list[WeatherEvent]
    page: PageInfo
    sources: list[SourceOut] = Field(description="Sources of the returned items")


class NewsPage(BaseModel):
    """Events reported by news and news-aggregator sources, each linking to its report."""

    items: list[EventSummary]
    page: PageInfo
    sources: list[SourceOut] = Field(
        description="News and aggregator sources searched; show their attribution"
    )
    note: str = Field(description="What these items are and are not")


class EventSources(BaseModel):
    """Where everything stored about one event came from."""

    event_id: str
    title: str
    source_records: list[SourceRecordOut] = Field(description="Origin record first")
    evidence: list[EventEvidenceOut]
    sources: list[SourceOut] = Field(description="Distinct sources, for attribution")
