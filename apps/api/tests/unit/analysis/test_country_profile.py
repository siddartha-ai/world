"""Pure parts of country profiles: windows, timeline gaps and honest section status."""

from datetime import UTC, date, datetime, timedelta

from worldnexus.modules.analysis.country_profile import (
    MAX_WINDOW_DAYS,
    SECTIONS,
    fill_timeline,
    section_status,
    window,
)

NOW = datetime(2026, 1, 20, 12, 0, tzinfo=UTC)


def test_window_is_clamped_to_one_day_and_a_year() -> None:
    assert window(0, NOW) == (NOW - timedelta(days=1), NOW)
    assert window(10_000, NOW)[0] == NOW - timedelta(days=MAX_WINDOW_DAYS)


def test_timeline_has_every_day_with_zeros_for_gaps() -> None:
    start, end = NOW - timedelta(days=3), NOW
    rows = [(date(2026, 1, 18), "weather", 2), (date(2026, 1, 18), "energy", 1)]
    days = fill_timeline(rows, start, end)
    assert [d.date for d in days] == [date(2026, 1, d) for d in (17, 18, 19, 20)]
    assert [d.total for d in days] == [0, 3, 0, 0]
    assert days[1].by_category == {"weather": 2, "energy": 1}


def test_section_status_separates_no_events_from_no_source() -> None:
    assert section_status(2, ("weather",), set()) == "available"
    assert section_status(0, ("weather",), {"weather"}) == "no_events"
    assert section_status(0, ("cybersecurity",), {"weather"}) == "unavailable"
    assert section_status(0, None, {"weather"}) == "no_events"
    assert section_status(0, None, set()) == "unavailable"


def test_sections_cover_the_requested_kinds_and_say_what_is_missing() -> None:
    keys = [s.key for s in SECTIONS]
    assert keys == [
        "recent",
        "natural_disasters",
        "weather",
        "finance",
        "cybersecurity",
        "technology",
        "energy",
    ]
    notes = {s.key: s.note for s in SECTIONS}
    assert "not stored" in notes["weather"]
    assert "no connected source" in notes["finance"]
