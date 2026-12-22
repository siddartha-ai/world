"""The briefing's wording: it restates counts and stored facts, nothing more."""

from worldnexus.modules.analysis.briefing import overview, selection_reason

START, END = "2026-12-17 12:00 UTC", "2026-12-18 12:00 UTC"


def test_overview_restates_the_counts() -> None:
    categories = [("Geopolitics", 1200), ("Weather", 30), ("Energy", 4), ("Finance", 1)]
    assert overview(1235, 41, categories, START, END) == [
        f"1,235 events between {START} and {END}, in 41 countries.",
        "Most events: Geopolitics (1,200), Weather (30), Energy (4).",
    ]


def test_overview_of_one_event_without_a_country() -> None:
    assert overview(1, 0, [("Weather", 1)], START, END) == [
        f"1 event between {START} and {END}.",
        "Most events: Weather (1).",
    ]


def test_overview_of_an_empty_window_says_so() -> None:
    assert overview(0, 0, [], START, END) == [f"No stored event matches between {START} and {END}."]


def test_reason_names_the_facts_behind_the_order() -> None:
    assert selection_reason("severe", 3) == "Severity severe, 3 reports"
    assert selection_reason("unknown", 1) == "Severity unknown, 1 report"
