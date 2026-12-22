"""Transparent risk indicators (ADR-0041). Pure functions, no I/O.

Three descriptive indicators, each computed from counts of stored events:

- **Activity against the usual range**: the events in the current window
  against a 90% range expected from the same country's and category's previous
  windows (Poisson, or negative binomial when the history is overdispersed).
- **Severity mix**: the share of rated events that are severe or extreme, with
  a Wilson interval.
- **Concentration**: the country's share of the category's events worldwide.

None of them is a forecast or a probability that something will happen. There
is no composite score: each indicator states its inputs and its uncertainty.
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final, Literal

METHOD_VERSION: Final = "risk-v1"
# Previous windows the usual range is estimated from.
BASELINE_WINDOWS: Final = 8
# Usable previous windows needed before a range is stated.
MIN_BASELINE_WINDOWS: Final = 4
# A window counts only when its sources were polled for at least this share of it.
MIN_COVERAGE: Final = 0.8
# Central share of the expected distribution called "usual".
RANGE_LEVEL: Final = 0.90
# Fewer rated events than this and no severity share is stated.
MIN_RATED: Final = 5
# Added to the baseline total so an all-zero history still has a usual range above 0.
SMOOTHING: Final = 0.5

ActivityState = Literal[
    "above_usual", "within_usual", "below_usual", "insufficient_history", "incomplete_coverage"
]
SeverityState = Literal["stated", "too_few_rated"]
Distribution = Literal["poisson", "negative_binomial"]

_Z_90: Final = 1.6448536269514722  # standard normal quantile for a two-sided 90% interval


@dataclass(frozen=True, slots=True)
class Window:
    """Events in one window and the share of it the contributing sources were polled for
    (None when a source recorded no polling windows, so coverage cannot be stated)."""

    events: int
    coverage: float | None


@dataclass(frozen=True, slots=True)
class UsualRange:
    expected: float
    lower: int
    upper: int
    distribution: Distribution
    windows_used: int


@dataclass(frozen=True, slots=True)
class Activity:
    state: ActivityState
    observed: int
    usual: UsualRange | None
    # observed / expected, when a range was stated.
    ratio: float | None
    coverage: float | None
    baseline: list[int]


@dataclass(frozen=True, slots=True)
class SeverityMix:
    state: SeverityState
    rated: int
    severe_or_extreme: int
    unrated: int
    share: float | None
    lower: float | None
    upper: float | None


@dataclass(frozen=True, slots=True)
class Concentration:
    country_events: int
    world_events: int
    share: float | None


def _usable(window: Window) -> bool:
    return window.coverage is None or window.coverage >= MIN_COVERAGE


def usual_range(
    baseline: Sequence[int], *, level: float = RANGE_LEVEL, allow_overdispersion: bool = True
) -> UsualRange:
    """The central ``level`` range of counts expected from ``baseline`` windows.

    Mean with a small smoothing term; when the sample variance exceeds the mean the
    counts are overdispersed and a negative binomial with matching moments is used,
    otherwise a Poisson (always, with ``allow_overdispersion=False``, which the backtest
    uses for comparison). Parameter uncertainty is not added (the backtest measures how
    often real counts fall inside).
    """
    n = len(baseline)
    if n == 0:
        raise ValueError("baseline must not be empty")
    mean = (sum(baseline) + SMOOTHING) / n
    variance = sum((x - mean) ** 2 for x in baseline) / (n - 1) if n > 1 else mean
    tail = (1 - level) / 2
    if allow_overdispersion and variance > mean * 1.0001:
        r = mean * mean / (variance - mean)
        p = r / (r + mean)
        lower = _quantile(lambda k: _nb_pmf(k, r, p), tail)
        upper = _quantile(lambda k: _nb_pmf(k, r, p), 1 - tail)
        distribution: Distribution = "negative_binomial"
    else:
        lower = _quantile(lambda k: _poisson_pmf(k, mean), tail)
        upper = _quantile(lambda k: _poisson_pmf(k, mean), 1 - tail)
        distribution = "poisson"
    return UsualRange(
        expected=mean, lower=lower, upper=upper, distribution=distribution, windows_used=n
    )


def activity(current: Window, previous: Sequence[Window]) -> Activity:
    """Compares the current window with the usual range from ``previous`` windows (most
    recent first). Windows with too little polling coverage are left out."""
    usable = [w.events for w in previous[:BASELINE_WINDOWS] if _usable(w)]
    if not _usable(current):
        return Activity("incomplete_coverage", current.events, None, None, current.coverage, usable)
    if len(usable) < MIN_BASELINE_WINDOWS:
        return Activity(
            "insufficient_history", current.events, None, None, current.coverage, usable
        )
    usual = usual_range(usable)
    if current.events > usual.upper:
        state: ActivityState = "above_usual"
    elif current.events < usual.lower:
        state = "below_usual"
    else:
        state = "within_usual"
    return Activity(
        state, current.events, usual, current.events / usual.expected, current.coverage, usable
    )


def severity_mix(counts: dict[str, int]) -> SeverityMix:
    """Share of rated events (any level but ``unknown``) that are severe or extreme."""
    unrated = counts.get("unknown", 0)
    rated = sum(n for level, n in counts.items() if level != "unknown")
    high = counts.get("severe", 0) + counts.get("extreme", 0)
    if rated < MIN_RATED:
        return SeverityMix("too_few_rated", rated, high, unrated, None, None, None)
    lower, upper = wilson_interval(high, rated)
    return SeverityMix("stated", rated, high, unrated, high / rated, lower, upper)


def concentration(country_events: int, world_events: int) -> Concentration:
    share = country_events / world_events if world_events > 0 else None
    return Concentration(country_events, world_events, share)


def wilson_interval(successes: int, trials: int, z: float = _Z_90) -> tuple[float, float]:
    """Wilson score interval for a proportion (90% by default)."""
    if trials <= 0:
        raise ValueError("trials must be positive")
    p = successes / trials
    denominator = 1 + z * z / trials
    centre = (p + z * z / (2 * trials)) / denominator
    half = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / denominator
    return max(0.0, centre - half), min(1.0, centre + half)


def _poisson_pmf(k: int, mean: float) -> float:
    return math.exp(k * math.log(mean) - mean - math.lgamma(k + 1))


def _nb_pmf(k: int, r: float, p: float) -> float:
    log = math.lgamma(k + r) - math.lgamma(r) - math.lgamma(k + 1)
    return math.exp(log + r * math.log(p) + k * math.log1p(-p))


def _quantile(pmf: Callable[[int], float], q: float, limit: int = 1_000_000) -> int:
    """Smallest k whose cumulative probability reaches q."""
    total = 0.0
    for k in range(limit):
        total += pmf(k)
        if total >= q - 1e-12:
            return k
    return limit
