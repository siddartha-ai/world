"""API schemas for risk indicators (ADR-0041). Descriptive indicators, not forecasts."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from worldnexus.modules.geo import CountryOut


class RiskWindow(BaseModel):
    start: datetime
    end: datetime
    days: int


class UsualRangeOut(BaseModel):
    expected: float = Field(
        description="Expected events per window from the baseline (smoothed mean)"
    )
    lower: int = Field(description="Lower end of the central 90% range")
    upper: int = Field(description="Upper end of the central 90% range")
    distribution: Literal["poisson", "negative_binomial"]
    windows_used: int = Field(description="Previous windows the range was estimated from")


class ActivityOut(BaseModel):
    """Events in the current window against the country's usual range for the category."""

    state: Literal[
        "above_usual", "within_usual", "below_usual", "insufficient_history", "incomplete_coverage"
    ]
    observed: int
    usual: UsualRangeOut | None
    ratio: float | None = Field(description="observed / expected, when a range is stated")
    coverage: float | None = Field(
        description="Share of the current window the contributing sources were polled for; "
        "null when a source records no polling windows"
    )
    baseline: list[int] = Field(description="Counts of the usable previous windows, latest first")


class SeverityMixOut(BaseModel):
    state: Literal["stated", "too_few_rated"]
    rated: int = Field(description="Events with a known severity level")
    severe_or_extreme: int
    unrated: int = Field(description="Events whose source gives no severity")
    share: float | None
    lower: float | None = Field(description="Wilson 90% interval")
    upper: float | None


class ConcentrationOut(BaseModel):
    country_events: int = Field(
        description="The country's events over the baseline and current windows"
    )
    world_events: int = Field(description="All events in the category over the same period")
    share: float | None


class CategoryRisk(BaseModel):
    category: str
    sources: list[str] = Field(description="Sources that reported the counted events")
    activity: ActivityOut
    severity: SeverityMixOut
    concentration: ConcentrationOut


class Unavailable(BaseModel):
    status: Literal["unavailable"] = "unavailable"
    reason: str


class CountryRisk(BaseModel):
    """Risk indicators for one country: what stored events show, with uncertainty. Not a
    prediction, not a probability, no combined score."""

    country: CountryOut
    method_version: str
    generated_at: datetime
    window: RiskWindow
    baseline_start: datetime
    categories: list[CategoryRisk]
    dependencies: Unavailable
    limitations: list[str]


class RiskOverviewItem(BaseModel):
    country: CountryOut
    category: str
    activity: ActivityOut


class RiskOverview(BaseModel):
    """Country and category pairs whose activity is above their usual range."""

    method_version: str
    generated_at: datetime
    window: RiskWindow
    states: dict[str, int] = Field(description="Country and category pairs per activity state")
    above_usual: list[RiskOverviewItem]
    limitations: list[str]
