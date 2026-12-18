"""The deduplication engine on SYNTHETIC reports: duplicates, near duplicates, unrelated events."""

from datetime import timedelta
from typing import Any

import pytest

from tests.fixtures.synthetic_reports import BASE_LON, OCCURRED, offset_lat, report
from worldnexus.modules.events.dedup import MatchProfile, compare, haversine_km
from worldnexus.modules.events.enrichment import enrich
from worldnexus.modules.events.models import DecisionOutcome, DecisionRule
from worldnexus.modules.events.schemas import CanonicalEvent


def profile(event: CanonicalEvent) -> MatchProfile:
    return MatchProfile.from_enrichment(enrich(event))


def decide(a: CanonicalEvent, b: CanonicalEvent) -> tuple[DecisionOutcome, DecisionRule, str]:
    decision = compare(profile(a), profile(b))
    return decision.outcome, decision.rule, decision.rationale


def quake(external_id: str, **overrides: Any) -> CanonicalEvent:
    values: dict[str, Any] = {  # Any: report() keyword arguments
        "title": "FIXTURE: M 4.5 - 10 km SSW of Fixtureville",
        "category": "natural-disaster",
        "subcategory": "earthquake",
        "precision": "exact",
        "place_name": "10 km SSW of Fixtureville",
        "source": "fixture-seismic",
    }
    values.update(overrides)
    return report(external_id, **values)


# --- duplicates ---------------------------------------------------------------------


def test_same_report_from_two_sources_is_a_duplicate() -> None:
    outcome, rule, rationale = decide(
        report("fixture-a"), report("fixture-b", source="fixture-other")
    )
    assert (outcome, rule) == (DecisionOutcome.DUPLICATE, DecisionRule.SAME_TITLE_TIME_PLACE)
    assert "same normalized title" in rationale


def test_shared_provider_identifier_is_a_duplicate_even_with_different_titles() -> None:
    a = quake("fx1", attributes={"cross_reference_ids": ["usgs:fx1", "usgs:fx9"]})
    b = quake(
        "fx9",
        title="FIXTURE: M 4.7 - Fixture Basin",
        occurred_at=OCCURRED + timedelta(seconds=20),
        lat=offset_lat(8),
        attributes={"cross_reference_ids": ["usgs:fx9"]},
    )
    outcome, rule, rationale = decide(a, b)
    assert (outcome, rule) == (DecisionOutcome.DUPLICATE, DecisionRule.SHARED_IDENTIFIER)
    assert "usgs:fx9" in rationale


# --- near duplicates -----------------------------------------------------------------


def test_slightly_different_reports_of_one_earthquake_are_near_duplicates() -> None:
    a = quake("fx1")
    b = quake(
        "fx2",
        title="FIXTURE: M 4.6 - 9 km SSW of Fixtureville",
        occurred_at=OCCURRED + timedelta(seconds=30),
        lat=offset_lat(5),
        source="fixture-other",
    )
    decision = compare(profile(a), profile(b))
    assert (decision.outcome, decision.rule) == (
        DecisionOutcome.NEAR_DUPLICATE,
        DecisionRule.WEIGHTED_SCORE,
    )
    assert decision.signals.distance_km == pytest.approx(5, abs=0.05)
    assert decision.signals.time_delta_seconds == 30
    assert float(decision.score) >= 0.70


def test_gdelt_style_reports_a_day_apart_with_shared_actors_are_near_duplicates() -> None:
    attributes = {"occurred_at_precision": "day", "actor1_name": "FIXTURE UNION"}
    day = OCCURRED.replace(hour=0, minute=0)
    a = report(
        "fixture-a",
        title="FIXTURE: Demonstrate or rally in Fixtureville",
        occurred_at=day,
        attributes=attributes,
    )
    b = report(
        "fixture-b",
        title="FIXTURE: Demonstrate in Fixtureville",
        occurred_at=day + timedelta(days=1),
        attributes=attributes,
    )
    decision = compare(profile(a), profile(b))
    assert (decision.outcome, decision.rule) == (
        DecisionOutcome.NEAR_DUPLICATE,
        DecisionRule.WEIGHTED_SCORE,
    )
    assert "1 day(s) apart" in decision.rationale


def test_place_words_do_not_make_different_events_similar() -> None:
    """GDELT titles are "<action> in <place>": the place must not carry the similarity."""
    place = "Fixtureville, Fixture Region, Fixtureland"
    a = report(
        "fixture-a", title=f"FIXTURE: Protest in {place}", subcategory=None, place_name=place
    )
    b = report(
        "fixture-b", title=f"FIXTURE: Assault in {place}", subcategory=None, place_name=place
    )
    decision = compare(profile(a), profile(b))
    assert decision.signals.title_similarity < 0.5
    assert not decision.outcome.groups


# --- unrelated events --------------------------------------------------------------------


def test_same_country_alone_never_groups() -> None:
    """Two protests in the same country, same day, same wording, but no usable points."""
    a = report("fixture-a", title="FIXTURE: Protest in Norway", location=None, country_code="NO")
    b = report("fixture-b", title="FIXTURE: Protest in Norway", location=None, country_code="NO")
    decision = compare(profile(a), profile(b))
    assert not decision.outcome.groups
    assert decision.outcome is DecisionOutcome.POSSIBLE_DUPLICATE
    assert decision.signals.shared_countries == ("NO",)
    assert "no usable points" in decision.rationale
    assert "a shared country alone is never evidence" in decision.rationale


def test_country_centroids_are_not_proximity() -> None:
    a = report("fixture-a", title="FIXTURE: Protest", precision="country", country_code="NO")
    b = report("fixture-b", title="FIXTURE: Protest", precision="country", country_code="NO")
    decision = compare(profile(a), profile(b))
    assert decision.signals.proximity_score is None
    assert not decision.outcome.groups


def test_same_country_far_apart_is_blocked_by_distance() -> None:
    a = report("fixture-a", country_code="NO")
    b = report("fixture-b", country_code="NO", lat=offset_lat(400), place_name="Fixturetown")
    outcome, rule, rationale = decide(a, b)
    assert (outcome, rule) == (DecisionOutcome.DISTINCT, DecisionRule.BLOCKED_DISTANCE)
    assert "never evidence" in rationale


def test_same_place_and_title_but_different_actors_is_not_grouped() -> None:
    a = report("fixture-a", attributes={"actor1_name": "FIXTURE STUDENTS"})
    b = report("fixture-b", attributes={"actor1_name": "FIXTURE FARMERS"})
    decision = compare(profile(a), profile(b))
    assert decision.signals.actor_conflict
    assert decision.outcome is DecisionOutcome.POSSIBLE_DUPLICATE
    assert "different actors" in decision.rationale


@pytest.mark.parametrize(
    ("b_overrides", "rule"),
    [
        ({"category": "weather", "subcategory": None}, DecisionRule.BLOCKED_CATEGORY),
        ({"subcategory": "armed-conflict"}, DecisionRule.BLOCKED_SUBCATEGORY),
        ({"occurred_at": OCCURRED + timedelta(hours=5)}, DecisionRule.BLOCKED_TIME),
        ({"lat": offset_lat(60)}, DecisionRule.BLOCKED_DISTANCE),
    ],
)
def test_blocking_rules(b_overrides: dict[str, Any], rule: DecisionRule) -> None:
    outcome, decided_by, _ = decide(report("fixture-a"), report("fixture-b", **b_overrides))
    assert (outcome, decided_by) == (DecisionOutcome.DISTINCT, rule)


def test_two_nearby_earthquakes_minutes_apart_are_distinct() -> None:
    a = quake("fx1")
    b = quake(
        "fx2",
        title="FIXTURE: M 3.1 - 4 km E of Fixturetown",
        occurred_at=OCCURRED + timedelta(minutes=10),
    )
    outcome, rule, _ = decide(a, b)
    assert (outcome, rule) == (DecisionOutcome.DISTINCT, DecisionRule.BLOCKED_TIME)


def test_different_reports_nearby_score_low() -> None:
    a = quake("fx1")
    b = quake(
        "fx2",
        title="FIXTURE: M 2.2 - 30 km N of Fixturetown",
        occurred_at=OCCURRED + timedelta(seconds=90),
        lat=offset_lat(60),
    )
    outcome, rule, _ = decide(a, b)
    assert (outcome, rule) == (DecisionOutcome.DISTINCT, DecisionRule.LOW_SIMILARITY)


def test_forecasts_for_consecutive_days_are_distinct() -> None:
    day = OCCURRED.replace(hour=0, minute=0)

    def forecast(external_id: str, offset_days: int) -> CanonicalEvent:
        start = day + timedelta(days=offset_days)
        return report(
            external_id,
            title=f"FIXTURE: Forecast: heavy rain in Fixtureville on {start.date()}",
            category="weather",
            subcategory=None,
            occurred_at=start,
            occurred_until=start + timedelta(days=1),
        )

    outcome, rule, _ = decide(forecast("fx1", 0), forecast("fx2", 1))
    assert (outcome, rule) == (DecisionOutcome.DISTINCT, DecisionRule.BLOCKED_TIME)


def test_decisions_are_symmetric_and_deterministic() -> None:
    a, b = quake("fx1"), quake("fx2", lat=offset_lat(5))
    first, second = compare(profile(a), profile(b)), compare(profile(b), profile(a))
    assert (first.outcome, first.rule, first.score) == (second.outcome, second.rule, second.score)
    assert compare(profile(a), profile(b)) == first


def test_haversine() -> None:
    assert haversine_km(lat1=0, lon1=BASE_LON, lat2=1, lon2=BASE_LON) == pytest.approx(
        111.195, abs=0.01
    )
