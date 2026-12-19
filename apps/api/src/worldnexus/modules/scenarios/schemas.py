"""Scenario Lab DTOs (ADR-0032)."""

import math
import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, field_validator, model_validator


def _finite(number: float) -> float:
    if not math.isfinite(number):
        raise ValueError("must be a finite number")
    return number


Finite = Annotated[float, AfterValidator(_finite)]


class ParameterSpec(BaseModel):
    key: str
    label: str
    unit: str
    description: str
    minimum: float
    maximum: float
    default: float
    default_low: float = Field(description="Default low end of the plausible range")
    default_high: float = Field(description="Default high end of the plausible range")
    step: float
    worse_when: Literal["higher", "lower"] = Field(
        description="Which end of the range the model treats as unfavourable"
    )
    group: Literal["shock", "assumption"]
    integer: bool


class MetricSpec(BaseModel):
    key: str
    label: str
    unit: str
    description: str
    worse_when: Literal["higher", "lower"]


class HorizonSpec(BaseModel):
    unit: Literal["week", "month"]
    minimum: int
    maximum: int
    default: int


class ScenarioModelSpec(BaseModel):
    """A deterministic scenario model: its parameters, outputs, assumptions and formulas."""

    key: str
    version: int
    title: str
    summary: str
    headline_metric: str
    horizon: HorizonSpec
    parameters: list[ParameterSpec]
    metrics: list[MetricSpec]
    assumptions: list[str]
    formulas: list[str]
    related_categories: list[str] = Field(
        description="Event categories shown next to the scenario as recorded observations"
    )


class ScenarioCatalog(BaseModel):
    models: list[ScenarioModelSpec] = Field(description="The latest version of each model")
    industries: list[str] = Field(description="Industries a scenario can be about")


class ParameterInput(BaseModel):
    value: Finite
    low: Finite = Field(description="Favourable or unfavourable end of the plausible range")
    high: Finite

    @model_validator(mode="after")
    def _ordered(self) -> "ParameterInput":
        if not self.low <= self.value <= self.high:
            raise ValueError("low <= value <= high is required")
        return self


class ScenarioRequest(BaseModel):
    model_key: str = Field(min_length=1, max_length=64)
    model_version: int | None = Field(
        default=None, ge=1, description="Omit for the model's latest version"
    )
    horizon: int = Field(ge=1, le=520, description="Periods to simulate (the model's unit)")
    inputs: dict[str, ParameterInput] = Field(
        default_factory=dict,
        max_length=32,
        description="Parameter key -> value and range; missing parameters take defaults",
    )
    country_codes: list[str] = Field(
        default_factory=list,
        max_length=4,
        description="ISO 3166-1 alpha-2 codes the scenario is about (labels it and selects "
        "observations; does not change the numbers)",
    )
    industry: str | None = Field(default=None, max_length=64)

    @field_validator("country_codes")
    @classmethod
    def _codes(cls, codes: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(code.strip().upper() for code in codes))
        if any(len(code) != 2 or not code.isalpha() for code in cleaned):
            raise ValueError("country codes are ISO 3166-1 alpha-2")
        return cleaned


class SaveScenarioRequest(ScenarioRequest):
    name: str = Field(min_length=1, max_length=120)
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("name")
    @classmethod
    def _name(cls, name: str) -> str:
        if not name.strip():
            raise ValueError("name must not be blank")
        return name.strip()


class MetricSummary(BaseModel):
    peak: float = Field(description="The value furthest from zero")
    peak_period: int
    final: float
    mean: float = Field(description="Mean over periods 1..horizon")


class CaseResult(BaseModel):
    case: Literal["best", "base", "worst"]
    parameters: dict[str, float]
    series: dict[str, list[float]] = Field(description="Metric -> one value per period")
    summary: dict[str, MetricSummary]


class SensitivityRow(BaseModel):
    parameter: str
    low: float
    high: float
    headline_at_low: float = Field(description="Headline peak with the parameter at low")
    headline_at_high: float
    swing: float


class ScenarioResults(BaseModel):
    periods: list[int]
    period_unit: Literal["week", "month"]
    headline_metric: str
    cases: list[CaseResult]
    sensitivity: list[SensitivityRow]


class ScenarioRef(BaseModel):
    code: str
    name: str


class ScenarioRun(BaseModel):
    """A computed scenario. Always hypothetical: model output, not observed data."""

    hypothetical: Literal[True] = True
    disclaimer: str
    model: ScenarioModelSpec
    horizon: int
    inputs: dict[str, ParameterInput] = Field(description="Every parameter, defaults filled in")
    countries: list[ScenarioRef]
    industry: str | None
    input_hash: str = Field(description="SHA-256 of model, version, horizon and inputs")
    results_hash: str
    results: ScenarioResults


class SavedScenario(ScenarioRun):
    id: uuid.UUID
    name: str
    notes: str | None
    created_at: datetime
    reproduced: bool | None = Field(
        description="Recomputing the stored inputs with the stored model version gave the "
        "stored results (null: that model version is no longer available)"
    )


class ScenarioListItem(BaseModel):
    id: uuid.UUID
    name: str
    created_at: datetime
    model_key: str
    model_version: int
    model_title: str
    horizon: int
    period_unit: str
    country_codes: list[str]
    industry: str | None
    headline_metric: str
    headline_base_peak: float | None


class ScenarioPage(BaseModel):
    items: list[ScenarioListItem]
    next_cursor: str | None
