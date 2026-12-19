"""Deterministic scenario engine (ADR-0032).

A scenario model is a pure function from parameter values and a horizon to one
series per metric: the percent change from a no-shock baseline in each period,
period 0 being the baseline itself. Nothing here reads stored observations or
the clock, so the same inputs always give the same results.

Every parameter carries a plausible range (low, high) next to its value. The
engine runs three cases from it: ``base`` (the values), ``worst`` (each
parameter at the end of its range that its model marks as unfavourable) and
``best`` (the other end). It also varies one parameter at a time across its
range for a sensitivity (tornado) table on the headline metric. The cases are
the ends of ranges a person chose, not probabilities or confidence intervals.
"""

import hashlib
import json
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Final, Literal

Direction = Literal["higher", "lower"]
CaseName = Literal["best", "base", "worst"]
PeriodUnit = Literal["week", "month"]
ParameterGroup = Literal["shock", "assumption"]

CASES: Final[tuple[CaseName, ...]] = ("best", "base", "worst")
DECIMALS: Final = 6  # results are rounded so stored and recomputed runs compare exactly

DISCLAIMER: Final = (
    "Hypothetical scenario from a deterministic model and the assumptions shown. "
    "It is not a forecast and does not predict real-world outcomes."
)

Series = dict[str, list[float]]
ComputeFn = Callable[[Mapping[str, float], int], Series]


class ScenarioInputError(ValueError):
    """Inputs that the model cannot run with; the message says which and why."""


@dataclass(frozen=True, slots=True)
class Parameter:
    key: str
    label: str
    unit: str
    description: str
    minimum: float
    maximum: float
    default: float
    default_low: float
    default_high: float
    step: float
    worse_when: Direction  # which end of the range is unfavourable (see the model's notes)
    group: ParameterGroup = "assumption"
    integer: bool = False

    def __post_init__(self) -> None:
        ordered = (
            self.minimum <= self.default_low <= self.default <= self.default_high <= self.maximum
        )
        if not ordered:
            raise ValueError(f"parameter {self.key}: defaults are not inside its bounds")


@dataclass(frozen=True, slots=True)
class Metric:
    key: str
    label: str
    unit: str
    description: str
    worse_when: Direction


@dataclass(frozen=True, slots=True)
class Horizon:
    unit: PeriodUnit
    minimum: int
    maximum: int
    default: int


@dataclass(frozen=True, slots=True)
class ScenarioModel:
    key: str
    version: int
    title: str
    summary: str
    parameters: tuple[Parameter, ...]
    metrics: tuple[Metric, ...]
    headline_metric: str
    horizon: Horizon
    assumptions: tuple[str, ...]
    formulas: tuple[str, ...]
    related_categories: tuple[str, ...]  # event categories shown as observations
    compute: ComputeFn = field(repr=False, compare=False)

    def parameter(self, key: str) -> Parameter:
        for parameter in self.parameters:
            if parameter.key == key:
                return parameter
        raise KeyError(key)

    def spec(self) -> dict[str, object]:
        """Everything about the model except its code, as stored with each saved run."""
        return {
            "key": self.key,
            "version": self.version,
            "title": self.title,
            "summary": self.summary,
            "headline_metric": self.headline_metric,
            "horizon": {
                "unit": self.horizon.unit,
                "minimum": self.horizon.minimum,
                "maximum": self.horizon.maximum,
                "default": self.horizon.default,
            },
            "parameters": [
                {
                    "key": p.key,
                    "label": p.label,
                    "unit": p.unit,
                    "description": p.description,
                    "minimum": p.minimum,
                    "maximum": p.maximum,
                    "default": p.default,
                    "default_low": p.default_low,
                    "default_high": p.default_high,
                    "step": p.step,
                    "worse_when": p.worse_when,
                    "group": p.group,
                    "integer": p.integer,
                }
                for p in self.parameters
            ],
            "metrics": [
                {
                    "key": m.key,
                    "label": m.label,
                    "unit": m.unit,
                    "description": m.description,
                    "worse_when": m.worse_when,
                }
                for m in self.metrics
            ],
            "assumptions": list(self.assumptions),
            "formulas": list(self.formulas),
            "related_categories": list(self.related_categories),
        }


@dataclass(frozen=True, slots=True)
class ParameterValue:
    value: float
    low: float
    high: float


@dataclass(frozen=True, slots=True)
class MetricSummary:
    peak: float  # the value furthest from zero (first one on ties)
    peak_period: int
    final: float
    mean: float  # over periods 1..horizon


@dataclass(frozen=True, slots=True)
class CaseResult:
    case: CaseName
    parameters: dict[str, float]
    series: Series
    summary: dict[str, MetricSummary]


@dataclass(frozen=True, slots=True)
class SensitivityRow:
    parameter: str
    low: float
    high: float
    headline_at_low: float
    headline_at_high: float
    swing: float


@dataclass(frozen=True, slots=True)
class ScenarioResults:
    periods: list[int]
    period_unit: PeriodUnit
    headline_metric: str
    cases: list[CaseResult]
    sensitivity: list[SensitivityRow]


# --- validation ----------------------------------------------------------------------


def _check_number(key: str, name: str, number: float) -> None:
    if not math.isfinite(number):
        raise ScenarioInputError(f"{key}: {name} must be a finite number")


def resolve_inputs(
    model: ScenarioModel, inputs: Mapping[str, ParameterValue]
) -> dict[str, ParameterValue]:
    """Every parameter of ``model`` with a checked value and range. Missing parameters take
    the model's defaults; unknown ones are an error."""
    unknown = sorted(set(inputs) - {p.key for p in model.parameters})
    if unknown:
        raise ScenarioInputError(f"unknown parameters for {model.key}: {', '.join(unknown)}")
    resolved: dict[str, ParameterValue] = {}
    for p in model.parameters:
        given = inputs.get(p.key) or ParameterValue(p.default, p.default_low, p.default_high)
        for name, number in (("value", given.value), ("low", given.low), ("high", given.high)):
            _check_number(p.key, name, number)
            if not p.minimum <= number <= p.maximum:
                raise ScenarioInputError(
                    f"{p.key}: {name} {number:g} is outside {p.minimum:g} to {p.maximum:g}"
                )
            if p.integer and number != int(number):
                raise ScenarioInputError(f"{p.key}: {name} must be a whole number")
        if not given.low <= given.value <= given.high:
            raise ScenarioInputError(f"{p.key}: the value must lie between low and high")
        resolved[p.key] = ParameterValue(float(given.value), float(given.low), float(given.high))
    return resolved


def check_horizon(model: ScenarioModel, horizon: int) -> None:
    h = model.horizon
    if not h.minimum <= horizon <= h.maximum:
        raise ScenarioInputError(
            f"horizon must be {h.minimum} to {h.maximum} {h.unit}s for {model.key}"
        )


# --- running ---------------------------------------------------------------------------


def _round(number: float) -> float:
    rounded = round(number, DECIMALS)
    return 0.0 if rounded == 0 else rounded  # no "-0.0" in stored results


def _evaluate(model: ScenarioModel, values: Mapping[str, float], horizon: int) -> Series:
    raw = model.compute(values, horizon)
    series: Series = {}
    for metric in model.metrics:
        points = raw[metric.key]
        if len(points) != horizon + 1:
            raise RuntimeError(f"{model.key}: {metric.key} has {len(points)} points")
        if not all(math.isfinite(v) for v in points):
            raise RuntimeError(f"{model.key}: {metric.key} is not finite")
        series[metric.key] = [_round(v) for v in points]
    return series


def summarize(points: list[float]) -> MetricSummary:
    peak_period = 0
    for period, value in enumerate(points):
        if abs(value) > abs(points[peak_period]):
            peak_period = period
    body = points[1:] or points
    return MetricSummary(
        peak=points[peak_period],
        peak_period=peak_period,
        final=points[-1],
        mean=_round(sum(body) / len(body)),
    )


def case_values(
    model: ScenarioModel, inputs: Mapping[str, ParameterValue]
) -> dict[CaseName, dict[str, float]]:
    """Parameter values for each case: base is the values; worst puts each parameter at its
    unfavourable end, best at the favourable one."""
    best: dict[str, float] = {}
    worst: dict[str, float] = {}
    for p in model.parameters:
        given = inputs[p.key]
        bad, good = (given.high, given.low) if p.worse_when == "higher" else (given.low, given.high)
        worst[p.key] = bad
        best[p.key] = good
    base = {key: given.value for key, given in inputs.items()}
    return {"best": best, "base": base, "worst": worst}


def run(
    model: ScenarioModel, inputs: Mapping[str, ParameterValue], horizon: int
) -> ScenarioResults:
    """Run the three cases and the sensitivity table. Raises ScenarioInputError on bad
    inputs."""
    check_horizon(model, horizon)
    resolved = resolve_inputs(model, inputs)
    values = case_values(model, resolved)
    cases = []
    for name in CASES:
        series = _evaluate(model, values[name], horizon)
        cases.append(
            CaseResult(
                case=name,
                parameters=values[name],
                series=series,
                summary={key: summarize(points) for key, points in series.items()},
            )
        )
    return ScenarioResults(
        periods=list(range(horizon + 1)),
        period_unit=model.horizon.unit,
        headline_metric=model.headline_metric,
        cases=cases,
        sensitivity=sensitivity(model, resolved, horizon),
    )


def sensitivity(
    model: ScenarioModel, inputs: Mapping[str, ParameterValue], horizon: int
) -> list[SensitivityRow]:
    """One row per parameter whose range is not a single value: the headline metric's peak
    with that parameter at its low and at its high end, the others at their values. Largest
    swing first."""
    base = {key: given.value for key, given in inputs.items()}
    rows = []
    for p in model.parameters:
        given = inputs[p.key]
        if given.low == given.high:
            continue
        at_low = summarize(
            _evaluate(model, {**base, p.key: given.low}, horizon)[model.headline_metric]
        ).peak
        at_high = summarize(
            _evaluate(model, {**base, p.key: given.high}, horizon)[model.headline_metric]
        ).peak
        rows.append(
            SensitivityRow(
                parameter=p.key,
                low=given.low,
                high=given.high,
                headline_at_low=at_low,
                headline_at_high=at_high,
                swing=_round(abs(at_high - at_low)),
            )
        )
    return sorted(rows, key=lambda row: (-row.swing, row.parameter))


# --- reproducibility -------------------------------------------------------------------


def canonical_json(payload: object) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(payload: object) -> str:
    return hashlib.sha256(canonical_json(payload).encode()).hexdigest()


def input_fingerprint(
    model: ScenarioModel, inputs: Mapping[str, ParameterValue], horizon: int
) -> dict[str, object]:
    """What determines a run's numbers: model key and version, horizon and every
    parameter's value and range (defaults filled in)."""
    return {
        "model": model.key,
        "version": model.version,
        "horizon": horizon,
        "inputs": {
            key: {"value": v.value, "low": v.low, "high": v.high}
            for key, v in sorted(inputs.items())
        },
    }


# --- path helpers shared by the models ----------------------------------------------


def shock_path(peak: float, ramp: int, retention_pct: float, horizon: int) -> list[float]:
    """A shock that rises linearly to ``peak`` over ``ramp`` periods (at least one), then
    keeps ``retention_pct`` percent of itself each further period. Period 0 is 0."""
    top = max(1, ramp)
    retention = retention_pct / 100
    path = [0.0]
    for t in range(1, horizon + 1):
        path.append(peak * t / top if t <= top else peak * retention ** (t - top))
    return path
