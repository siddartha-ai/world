"""Backtest of the activity indicator against historical counts (ADR-0041).

For every window that has a full baseline before it, the usual range is computed
from the previous windows only and the window's real count is checked against
it. A well-calibrated 90% range holds about 90% of real counts; much less means
the indicator would call ordinary variation unusual. Pure functions plus a
reader for the recorded USGS catalog used in the documented evaluation.
"""

import csv
import gzip
import io
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Final

from worldnexus.modules.risk.indicators import BASELINE_WINDOWS, RANGE_LEVEL, usual_range

# Series with fewer events than this in total are left out of the backtest.
MIN_SERIES_EVENTS: Final = 30


@dataclass(slots=True)
class Tally:
    tested: int = 0
    inside: int = 0
    above: int = 0
    below: int = 0

    def add(self, observed: int, lower: int, upper: int) -> None:
        self.tested += 1
        if observed > upper:
            self.above += 1
        elif observed < lower:
            self.below += 1
        else:
            self.inside += 1

    @property
    def coverage(self) -> float | None:
        return self.inside / self.tested if self.tested else None


@dataclass(slots=True)
class Backtest:
    """Results of the method as built (``chosen``) and of a Poisson-only variant."""

    series: int = 0
    chosen: Tally = field(default_factory=Tally)
    poisson_only: Tally = field(default_factory=Tally)
    by_distribution: dict[str, Tally] = field(default_factory=dict)


def backtest(series: Iterable[Sequence[int]], *, baseline: int = BASELINE_WINDOWS) -> Backtest:
    """Each series is a run of consecutive window counts, oldest first."""
    result = Backtest()
    for counts in series:
        if len(counts) <= baseline:
            continue
        result.series += 1
        for t in range(baseline, len(counts)):
            history = list(reversed(counts[t - baseline : t]))
            chosen = usual_range(history)
            result.chosen.add(counts[t], chosen.lower, chosen.upper)
            result.by_distribution.setdefault(chosen.distribution, Tally()).add(
                counts[t], chosen.lower, chosen.upper
            )
            plain = usual_range(history, allow_overdispersion=False)
            result.poisson_only.add(counts[t], plain.lower, plain.upper)
    return result


def window_counts(
    events: Iterable[tuple[datetime, str]], *, start: datetime, end: datetime, window: timedelta
) -> dict[str, list[int]]:
    """Counts per group in consecutive windows of ``window`` from ``start`` to ``end``
    (a trailing partial window is dropped)."""
    windows = int((end - start) / window)
    counts: dict[str, list[int]] = {}
    for moment, group in events:
        index = int((moment - start) / window)
        if 0 <= index < windows:
            counts.setdefault(group, [0] * windows)[index] += 1
    return counts


def usgs_region(place: str) -> str:
    """The region a USGS catalog place names: the text after the last comma ("..., Japan"),
    else the whole place (Flinn-Engdahl names such as "Kermadec Islands region")."""
    text = place.strip()
    return text.rsplit(",", 1)[-1].strip() if "," in text else text


def read_usgs_catalog(path: Path) -> list[tuple[datetime, str]]:
    """(time, region) for every row of a recorded FDSN CSV response (optionally gzipped)."""
    raw = path.read_bytes()
    text = gzip.decompress(raw).decode() if path.suffix == ".gz" else raw.decode()
    rows = csv.DictReader(io.StringIO(text))
    return [
        (datetime.fromisoformat(row["time"].replace("Z", "+00:00")), usgs_region(row["place"]))
        for row in rows
        if row.get("place")
    ]


@dataclass(frozen=True, slots=True)
class CatalogEvaluation:
    window_days: int
    start: datetime
    end: datetime
    events: int
    groups_total: int
    result: Backtest
    level: float = RANGE_LEVEL


def evaluate_catalog(
    events: Sequence[tuple[datetime, str]],
    *,
    start: datetime,
    end: datetime,
    window_days: int,
    min_events: int = MIN_SERIES_EVENTS,
) -> CatalogEvaluation:
    counts = window_counts(events, start=start, end=end, window=timedelta(days=window_days))
    kept = [c for c in counts.values() if sum(c) >= min_events]
    return CatalogEvaluation(
        window_days=window_days,
        start=start,
        end=end,
        events=len(events),
        groups_total=len(counts),
        result=backtest(kept),
    )
