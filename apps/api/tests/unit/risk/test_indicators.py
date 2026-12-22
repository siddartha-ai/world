"""Risk indicators (ADR-0041): the statistics, coverage rules and the backtest.

Series here are SYNTHETIC test input (seeded random draws or hand-written counts),
except the documented evaluation, which reads the recorded USGS catalog.
"""

import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from worldnexus.modules.risk.evaluation import (
    backtest,
    evaluate_catalog,
    read_usgs_catalog,
    usgs_region,
    window_counts,
)
from worldnexus.modules.risk.indicators import (
    MIN_BASELINE_WINDOWS,
    Window,
    activity,
    concentration,
    severity_mix,
    usual_range,
    wilson_interval,
)
from worldnexus.modules.risk.service import InvalidWindowError, risk_window, window_coverage
from worldnexus.modules.sources import SourceCoverage

CATALOG = Path(__file__).resolve().parents[2] / "fixtures/risk_eval/usgs-m5.5-2016-2025.csv.gz"
T0 = datetime(2026, 1, 1, tzinfo=UTC)


def _poisson(rng: random.Random, mean: float) -> int:
    # Knuth's method: fine for the small means used here.
    limit, k, p = pow(2.718281828459045, -mean), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


class TestUsualRange:
    def test_poisson_for_steady_counts(self) -> None:
        usual = usual_range([4, 5, 4, 5, 4, 5, 4, 5])
        assert usual.distribution == "poisson"
        assert usual.expected == pytest.approx(36.5 / 8)
        assert usual.lower <= 4 <= 5 <= usual.upper
        assert usual.windows_used == 8

    def test_negative_binomial_widens_for_overdispersed_counts(self) -> None:
        bursty = [0, 0, 12, 1, 0, 9, 0, 2]
        usual = usual_range(bursty)
        plain = usual_range(bursty, allow_overdispersion=False)
        assert usual.distribution == "negative_binomial"
        assert usual.upper > plain.upper

    def test_all_zero_history_still_has_a_range(self) -> None:
        # Smoothing keeps one event within the usual range; two are above it.
        usual = usual_range([0] * 8)
        assert usual.expected == pytest.approx(0.5 / 8)
        assert (usual.lower, usual.upper) == (0, 1)

    def test_empty_baseline_is_rejected(self) -> None:
        with pytest.raises(ValueError):
            usual_range([])


class TestActivity:
    def test_states(self) -> None:
        history = [Window(5, 1.0)] * 8
        assert activity(Window(30, 1.0), history).state == "above_usual"
        assert activity(Window(5, 1.0), history).state == "within_usual"
        assert activity(Window(0, 1.0), history).state == "below_usual"

    def test_ratio_and_baseline_are_reported(self) -> None:
        result = activity(Window(10, None), [Window(5, None)] * 8)
        assert result.usual is not None
        assert result.ratio == pytest.approx(10 / (40.5 / 8))
        assert result.baseline == [5] * 8
        assert result.coverage is None

    def test_poorly_covered_windows_are_left_out(self) -> None:
        previous = [Window(5, 1.0)] * 3 + [Window(0, 0.2)] * 5
        result = activity(Window(5, 1.0), previous)
        assert result.state == "insufficient_history"
        assert result.baseline == [5, 5, 5]
        assert len(result.baseline) < MIN_BASELINE_WINDOWS

    def test_incomplete_current_window_is_not_compared(self) -> None:
        result = activity(Window(50, 0.5), [Window(5, 1.0)] * 8)
        assert result.state == "incomplete_coverage"
        assert result.usual is None


class TestSeverityAndConcentration:
    def test_share_with_wilson_interval(self) -> None:
        mix = severity_mix({"severe": 3, "extreme": 1, "minor": 6, "unknown": 9})
        assert mix.state == "stated"
        assert (mix.rated, mix.severe_or_extreme, mix.unrated) == (10, 4, 9)
        assert mix.share == pytest.approx(0.4)
        assert mix.lower is not None and mix.upper is not None
        assert mix.lower < 0.4 < mix.upper

    def test_too_few_rated(self) -> None:
        mix = severity_mix({"unknown": 40, "severe": 2})
        assert mix.state == "too_few_rated"
        assert mix.share is None

    def test_wilson_bounds(self) -> None:
        low, high = wilson_interval(0, 10)
        assert low == 0.0 and 0 < high < 0.3
        with pytest.raises(ValueError):
            wilson_interval(1, 0)

    def test_concentration(self) -> None:
        assert concentration(3, 12).share == 0.25
        assert concentration(0, 0).share is None


class TestCoverage:
    END = T0 + timedelta(days=7)

    def _source(
        self, windows: list[tuple[datetime, datetime]], unknown_until: datetime | None = None
    ) -> SourceCoverage:
        return SourceCoverage(slug="s", name="S", windows=windows, unknown_until=unknown_until)

    def test_share_of_the_window_polled(self) -> None:
        half = {"s": self._source([(T0, T0 + timedelta(days=3, hours=12))])}
        assert window_coverage(["s"], half, {}, T0, self.END) == pytest.approx(0.5)

    def test_unpolled_source_counts_as_not_watching(self) -> None:
        assert window_coverage(["s"], {}, {}, T0, self.END) == 0.0

    def test_windowless_source_is_unknown_after_its_first_event(self) -> None:
        coverage = {"s": self._source([], unknown_until=self.END)}
        before = {"s": T0 - timedelta(days=30)}
        assert window_coverage(["s"], coverage, before, T0, self.END) is None
        assert window_coverage(["s"], coverage, {"s": self.END}, T0, self.END) == 0.0
        midway = {"s": T0 + timedelta(days=5, hours=6)}
        assert window_coverage(["s"], coverage, midway, T0, self.END) == pytest.approx(0.25)

    def test_a_first_run_without_a_window_does_not_hide_later_gaps(self) -> None:
        polled = [(T0, T0 + timedelta(days=1))]
        coverage = {"s": self._source(polled, unknown_until=T0)}
        before = {"s": T0 - timedelta(days=30)}
        assert window_coverage(["s"], coverage, before, T0, self.END) == pytest.approx(1 / 7)

    def test_window_choice(self) -> None:
        end, window = risk_window(30, datetime(2026, 5, 1, 13, 47, 5, tzinfo=UTC))
        assert end == datetime(2026, 5, 1, 13, tzinfo=UTC)
        assert window == timedelta(days=30)
        with pytest.raises(InvalidWindowError):
            risk_window(14, T0)


class TestBacktest:
    def test_poisson_series_are_calibrated(self) -> None:
        rng = random.Random(20261222)  # noqa: S311 - reproducible test data, not security
        series = [[_poisson(rng, mean) for _ in range(120)] for mean in (0.5, 2, 6, 15)]
        result = backtest(series)
        assert result.series == 4
        assert result.chosen.tested == 4 * (120 - 8)
        coverage = result.chosen.coverage
        assert coverage is not None and 0.85 <= coverage <= 0.99
        assert result.chosen.above / result.chosen.tested <= 0.08

    def test_overdispersion_handling_beats_poisson_on_bursty_series(self) -> None:
        rng = random.Random(7)  # noqa: S311 - reproducible test data, not security
        # Bursts: a quiet mean of 1 with occasional clusters (mixture), like aftershocks.
        series = [
            [_poisson(rng, 12 if rng.random() < 0.15 else 1) for _ in range(150)] for _ in range(6)
        ]
        result = backtest(series)
        assert result.chosen.coverage is not None and result.poisson_only.coverage is not None
        assert result.chosen.above < result.poisson_only.above

    def test_short_series_are_skipped(self) -> None:
        assert backtest([[1, 2, 3]]).series == 0

    def test_window_counts_and_regions(self) -> None:
        events = [
            (T0 + timedelta(days=1), "Japan"),
            (T0 + timedelta(days=8), "Japan"),
            (T0 + timedelta(days=9), "Chile"),
            (T0 + timedelta(days=30), "Japan"),  # past the last full window
        ]
        counts = window_counts(
            events, start=T0, end=T0 + timedelta(days=21), window=timedelta(days=7)
        )
        assert counts == {"Japan": [1, 1, 0], "Chile": [0, 1, 0]}
        assert usgs_region("45 km SW of Hachinohe, Japan") == "Japan"
        assert usgs_region("Kermadec Islands region") == "Kermadec Islands region"


def test_documented_evaluation_on_the_recorded_usgs_catalog() -> None:
    """The figures in docs/architecture/risk-intelligence.md (regression)."""
    events = read_usgs_catalog(CATALOG)
    assert len(events) == 4582
    result = evaluate_catalog(
        events,
        start=datetime(2016, 1, 1, tzinfo=UTC),
        end=datetime(2026, 1, 1, tzinfo=UTC),
        window_days=30,
    ).result
    assert result.series == 32
    assert result.chosen.tested == 3616
    assert result.chosen.coverage == pytest.approx(0.9535, abs=5e-4)
    assert result.chosen.above == 163
    assert result.poisson_only.above == 185
