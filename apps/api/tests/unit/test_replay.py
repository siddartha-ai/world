"""Replay helpers (ADR-0033): bucket sizes and coverage."""

from datetime import UTC, datetime, timedelta

import pytest

from worldnexus.modules.events.replay import InvalidTimelineError, bucket_coverage, choose_step
from worldnexus.modules.sources import SourceCoverage

T0 = datetime(2026, 3, 1, tzinfo=UTC)


@pytest.mark.parametrize(
    ("span", "expected"),
    [
        (timedelta(hours=6), timedelta(hours=1)),
        (timedelta(days=10), timedelta(hours=1)),
        (timedelta(days=11), timedelta(hours=3)),
        (timedelta(days=60), timedelta(hours=6)),
        (timedelta(days=200), timedelta(days=1)),
        (timedelta(days=1000), timedelta(days=7)),
    ],
)
def test_choose_step_targets_about_240_buckets(span: timedelta, expected: timedelta) -> None:
    assert choose_step(T0, T0 + span, None) == expected


def test_choose_step_honours_and_bounds_a_requested_size() -> None:
    assert choose_step(T0, T0 + timedelta(days=2), 7200) == timedelta(hours=2)
    with pytest.raises(InvalidTimelineError):
        choose_step(T0, T0 + timedelta(days=60), 3600)
    with pytest.raises(InvalidTimelineError):
        choose_step(T0, T0 + timedelta(days=365 * 30), None)


def _source(*windows: tuple[int, int], windowless: bool = False) -> SourceCoverage:
    return SourceCoverage(
        slug="s",
        name="S",
        windows=[(T0 + timedelta(hours=a), T0 + timedelta(hours=b)) for a, b in windows],
        windowless=windowless,
    )


def test_bucket_coverage() -> None:
    hour = (T0, T0 + timedelta(hours=1))
    assert bucket_coverage(*hour, []) == "not_covered"
    assert bucket_coverage(*hour, [_source((0, 1))]) == "covered"
    # Two sources together cover it.
    halves = [
        SourceCoverage("a", "A", [(T0, T0 + timedelta(minutes=30))], False),
        SourceCoverage("b", "B", [(T0 + timedelta(minutes=20), T0 + timedelta(hours=2))], False),
    ]
    assert bucket_coverage(*hour, halves) == "covered"
    assert bucket_coverage(*hour, [halves[0]]) == "partial"
    assert bucket_coverage(*hour, [_source(windowless=True)]) == "unknown"
    assert bucket_coverage(*hour, [_source((0, 1), windowless=True)]) == "covered"
