"""Timeline bucketing for the dashboard stats (pure functions)."""

from datetime import UTC, datetime, timedelta

import pytest

from worldnexus.modules.events.read_service import bucket_size, fill_timeline

T0 = datetime(2026, 3, 1, tzinfo=UTC)


@pytest.mark.parametrize(
    ("span", "expected"),
    [
        (timedelta(hours=1), timedelta(minutes=5)),
        (timedelta(hours=6), timedelta(minutes=15)),
        (timedelta(hours=24), timedelta(minutes=30)),
        (timedelta(days=7), timedelta(hours=6)),
        (timedelta(days=30), timedelta(days=1)),
        (timedelta(days=365), timedelta(days=8)),
    ],
)
def test_bucket_size_keeps_about_48_buckets(span: timedelta, expected: timedelta) -> None:
    assert bucket_size(span) == expected
    assert span / bucket_size(span) <= 48


def test_fill_timeline_includes_empty_buckets() -> None:
    buckets = fill_timeline(
        T0, T0 + timedelta(hours=3), timedelta(hours=1), [(T0 + timedelta(hours=1), 4)]
    )
    assert [(b.start, b.count) for b in buckets] == [
        (T0, 0),
        (T0 + timedelta(hours=1), 4),
        (T0 + timedelta(hours=2), 0),
    ]
