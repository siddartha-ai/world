"""Risk indicator service (ADR-0041): counts from the events module, polling coverage
from the sources module, statistics from ``indicators``. No HTTP types, no SQL."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.core.errors import AppError
from worldnexus.modules.events import (
    WindowCount,
    category_totals,
    country_severity_counts,
    source_first_occurrences,
    window_counts,
)
from worldnexus.modules.geo import countries_by_alpha2, get_country
from worldnexus.modules.risk.indicators import (
    BASELINE_WINDOWS,
    METHOD_VERSION,
    Activity,
    Window,
    activity,
    concentration,
    severity_mix,
)
from worldnexus.modules.risk.schemas import (
    ActivityOut,
    CategoryRisk,
    ConcentrationOut,
    CountryRisk,
    RiskOverview,
    RiskOverviewItem,
    RiskWindow,
    SeverityMixOut,
    Unavailable,
    UsualRangeOut,
)
from worldnexus.modules.sources import SourceCoverage, ingestion_coverage

WINDOW_DAYS: Final = (7, 30)
MAX_OVERVIEW_ITEMS: Final = 50

LIMITATIONS: Final = (
    "Indicators describe stored events only. They are not forecasts and not probabilities "
    "that anything will happen.",
    "Counts follow source coverage: a source that reports more about some countries makes "
    "them look more active. GDELT counts news coverage, not incidents.",
    "The usual range comes from the previous eight windows of the same country and category; "
    "a long-term trend or a new source shifts it.",
    "Windows in which the contributing sources were polled for less than 80% of the time "
    "are left out; when a source records no polling windows, coverage is unknown.",
    "Events placed in several countries count for each of them.",
    "There is no combined risk score: each indicator is shown with its own inputs.",
)
DEPENDENCIES_REASON: Final = (
    "No connected source provides trade, energy, supply-chain or other dependency data, so "
    "no dependency indicator is computed."
)


class UnknownCountryError(AppError):
    status_code = 404
    title = "Country not found"
    code = "country_not_found"


class InvalidWindowError(AppError):
    status_code = 422
    title = "Invalid window"
    code = "invalid_window"


def risk_window(days: int, now: datetime) -> tuple[datetime, timedelta]:
    """End (``now`` floored to the hour, so results are stable within an hour) and length."""
    if days not in WINDOW_DAYS:
        raise InvalidWindowError(detail=f"window_days must be one of {list(WINDOW_DAYS)}.")
    end = now.replace(minute=0, second=0, microsecond=0)
    return end, timedelta(days=days)


def window_coverage(
    sources: Sequence[str],
    coverage: dict[str, SourceCoverage],
    first_events: dict[str, datetime],
    start: datetime,
    end: datetime,
) -> float | None:
    """The smallest share of [start, end) any contributing source was polled for.

    Where a source's runs recorded no polling window its coverage is unknown: after its
    earliest stored event it counts as unknown (None), before it as not watching, and a
    window it only partly reaches counts for the part after that event.
    """
    shares: list[float] = []
    unknown = False
    span = (end - start).total_seconds()
    for slug in sources:
        source = coverage.get(slug)
        if source is None or source.unknown_at(start):
            first = first_events.get(slug)
            if first is None or first >= end:
                shares.append(0.0)
            elif first > start:
                shares.append((end - first).total_seconds() / span)
            else:
                unknown = True
            continue
        covered = sum(
            max(0.0, (min(b, end) - max(a, start)).total_seconds()) for a, b in source.windows
        )
        shares.append(min(1.0, covered / span))
    if shares and min(shares) < 1.0:
        return min(shares)
    return None if unknown or not shares else min(shares)


def _series(
    rows: Sequence[WindowCount],
) -> dict[tuple[str, str], tuple[list[int], set[str]]]:
    """(country, category) -> (counts per window index, contributing sources)."""
    series: dict[tuple[str, str], tuple[list[int], set[str]]] = {}
    for row in rows:
        counts, sources = series.setdefault(
            (row.country, row.category), ([0] * (BASELINE_WINDOWS + 1), set())
        )
        if 0 <= row.index <= BASELINE_WINDOWS:
            counts[row.index] += row.events
        if row.source:
            sources.add(row.source)
    return series


def _activity(
    counts: list[int],
    sources: set[str],
    coverage: dict[str, SourceCoverage],
    first_events: dict[str, datetime],
    end: datetime,
    window: timedelta,
) -> Activity:
    windows = []
    for i, n in enumerate(counts):
        w_end = end - window * i
        share = window_coverage(sorted(sources), coverage, first_events, w_end - window, w_end)
        windows.append(Window(n, share))
    return activity(windows[0], windows[1:])


def _activity_out(value: Activity) -> ActivityOut:
    return ActivityOut(
        state=value.state,
        observed=value.observed,
        usual=None if value.usual is None else UsualRangeOut(**asdict(value.usual)),
        ratio=value.ratio,
        coverage=value.coverage,
        baseline=value.baseline,
    )


@dataclass(frozen=True, slots=True)
class _Inputs:
    series: dict[tuple[str, str], tuple[list[int], set[str]]]
    coverage: dict[str, SourceCoverage]
    first_events: dict[str, datetime]
    start: datetime

    def activity(
        self, counts: list[int], sources: set[str], end: datetime, window: timedelta
    ) -> Activity:
        return _activity(counts, sources, self.coverage, self.first_events, end, window)


async def _inputs(
    session: AsyncSession, end: datetime, window: timedelta, code: str | None, now: datetime
) -> _Inputs:
    windows = BASELINE_WINDOWS + 1
    start = end - window * windows
    rows = await window_counts(session, end=end, window=window, windows=windows, code=code)
    # Up to now, not ``end`` (the full hour before it): a source first polled minutes ago
    # was not watching earlier, which differs from one that never recorded its polling.
    coverage = {c.slug: c for c in await ingestion_coverage(session, start, now)}
    return _Inputs(_series(rows), coverage, await source_first_occurrences(session), start)


async def country_risk(
    session: AsyncSession, code: str, *, window_days: int, now: datetime
) -> CountryRisk:
    end, window = risk_window(window_days, now)
    country = await get_country(session, code)
    if country is None:
        raise UnknownCountryError(detail=f"No country with ISO code {code!r}.")
    inputs = await _inputs(session, end, window, country.code, now)
    start = inputs.start
    severities: dict[str, dict[str, int]] = defaultdict(dict)
    for category, level, n in await country_severity_counts(
        session, country.code, start=end - window, end=end
    ):
        severities[category][level] = n
    totals = await category_totals(session, start=start, end=end)

    categories = []
    for (_, category), (counts, sources) in sorted(inputs.series.items()):
        mix = severity_mix(severities.get(category, {}))
        share = concentration(sum(counts), totals.get(category, 0))
        categories.append(
            CategoryRisk(
                category=category,
                sources=sorted(sources),
                activity=_activity_out(inputs.activity(counts, sources, end, window)),
                severity=SeverityMixOut(**asdict(mix)),
                concentration=ConcentrationOut(**asdict(share)),
            )
        )
    return CountryRisk(
        country=country,
        method_version=METHOD_VERSION,
        generated_at=now,
        window=RiskWindow(start=end - window, end=end, days=window_days),
        baseline_start=start,
        categories=categories,
        dependencies=Unavailable(reason=DEPENDENCIES_REASON),
        limitations=list(LIMITATIONS),
    )


async def risk_overview(
    session: AsyncSession, *, window_days: int, now: datetime, limit: int = MAX_OVERVIEW_ITEMS
) -> RiskOverview:
    end, window = risk_window(window_days, now)
    inputs = await _inputs(session, end, window, None, now)
    states: dict[str, int] = defaultdict(int)
    above: list[tuple[str, str, Activity]] = []
    for (country, category), (counts, sources) in inputs.series.items():
        result = inputs.activity(counts, sources, end, window)
        states[result.state] += 1
        if result.state == "above_usual":
            above.append((country, category, result))
    above.sort(key=lambda item: (-(item[2].ratio or 0.0), item[0], item[1]))
    known = await countries_by_alpha2(session, {c for c, _, _ in above})
    items = [
        RiskOverviewItem(country=known[c], category=cat, activity=_activity_out(result))
        for c, cat, result in above
        if c in known
    ][: max(0, limit)]
    return RiskOverview(
        method_version=METHOD_VERSION,
        generated_at=now,
        window=RiskWindow(start=end - window, end=end, days=window_days),
        states=dict(states),
        above_usual=items,
        limitations=list(LIMITATIONS),
    )


async def database_series(
    session: AsyncSession, *, window_days: int, windows: int, now: datetime
) -> list[list[int]]:
    """Stored counts per country and category over ``windows`` past windows, oldest
    first, starting at the first window all contributing sources had reached (their
    earliest stored event), for the backtest."""
    end, window = risk_window(window_days, now)
    rows = await window_counts(session, end=end, window=window, windows=windows)
    first_events = await source_first_occurrences(session)
    grouped: dict[tuple[str, str], tuple[list[int], set[str]]] = {}
    for row in rows:
        counts, sources = grouped.setdefault((row.country, row.category), ([0] * windows, set()))
        if 0 <= row.index < windows:
            counts[row.index] += row.events
        if row.source:
            sources.add(row.source)
    series = []
    for counts, sources in grouped.values():
        known = [first_events[s] for s in sources if s in first_events]
        if not known:
            continue
        reached = max(known)
        # Index i covers [end - (i+1)w, end - iw): keep windows starting at or after `reached`.
        usable = [n for i, n in enumerate(counts) if end - window * (i + 1) >= reached]
        series.append(list(reversed(usable)))
    return series
