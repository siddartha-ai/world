"""Correlation rules (ADR-0028) on the synthetic evaluation set and edge cases.

The evaluation set (tests/fixtures/correlation_eval/cases.json) is SYNTHETIC:
invented pairs, half of them false-positive traps (timing alone, distant
points, denied links, incompatible categories, a shared country alone).
"""

import json
import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from worldnexus.modules.analysis.correlation import (
    LABEL_BANDS,
    LABEL_TTL,
    RULES,
    CorrelationLabel,
    Entity,
    RelationType,
    Subject,
    correlate,
    evaluate,
    explain,
    find_attribution,
    rules_touching,
)
from worldnexus.modules.analysis.correlation_service import _evidence
from worldnexus.modules.events import EventDigest

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
NOW = datetime(2026, 12, 15, tzinfo=UTC)
CASES_PATH = Path(__file__).resolve().parents[2] / "fixtures/correlation_eval/cases.json"
CASES: list[dict[str, Any]] = json.loads(CASES_PATH.read_text())["cases"]


def subject(spec: dict[str, Any], *, cluster: uuid.UUID | None = None) -> Subject:
    lat, lon = spec.get("lat"), spec.get("lon")
    record = uuid.uuid4()
    when = T0 + timedelta(hours=spec.get("occurred_hours", 0))
    digest = EventDigest(
        id=uuid.uuid4(),
        title=spec["title"],
        description=None,
        category=spec["category"],
        subcategory=spec.get("subcategory"),
        status=spec.get("status", "active"),
        severity_level="moderate",
        occurred_at=when,
        occurred_until=None,
        first_seen_at=when,
        last_seen_at=when,
        lat=lat,
        lon=lon,
        location_precision="exact" if lat is not None else "country",
        place_name=None,
        country_codes=tuple(spec.get("country_codes", ())),
        primary_country_code=None,
        organizations=(),
        persons=(),
        usable_for_proximity=lat is not None,
        cluster_id=cluster or uuid.uuid4(),
        cluster_report_count=1,
        source_record_ids=(record,),
    )
    texts = ((record, spec["text"]),) if "text" in spec else ()
    entities = frozenset(Entity(t, n) for t, n in spec.get("entities", ()))
    return Subject(digest=digest, texts=texts, entities=entities)


def pair(case: dict[str, Any]) -> tuple[Subject, Subject]:
    shared = uuid.uuid4() if case.get("same_cluster") else None
    return subject(case["driver"], cluster=shared), subject(case["exposed"], cluster=shared)


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_evaluation_case(case: dict[str, Any]) -> None:
    driver, exposed = pair(case)
    found = correlate(driver, exposed, now=NOW)
    expected = case["expected"]
    if expected is None:
        assert found == [], f"{case['id']}: {[(c.relation_type, c.label) for c in found]}"
        return
    assert len(found) == 1, f"{case['id']}: {[(c.relation_type, c.label) for c in found]}"
    correlation = found[0]
    assert correlation.from_event_id == driver.digest.id
    assert correlation.to_event_id == exposed.digest.id
    assert correlation.relation_type.value == expected["relation_type"]
    assert correlation.label.value == expected["label"]


def test_evaluation_set_covers_every_relation_label_and_trap() -> None:
    expected = [c["expected"] for c in CASES if c["expected"]]
    assert {e["relation_type"] for e in expected} == {r.value for r in RelationType}
    assert {e["label"] for e in expected} == {label.value for label in CorrelationLabel}
    assert sum(1 for c in CASES if c["expected"] is None) >= 10


def test_evaluation_set_has_no_false_positives_and_full_recall() -> None:
    false_positives = 0
    recalled = 0
    for case in CASES:
        found = correlate(*pair(case), now=NOW)
        if case["expected"] is None:
            false_positives += bool(found)
        elif found and found[0].label.value == case["expected"]["label"]:
            recalled += 1
    assert false_positives == 0
    assert recalled == sum(1 for c in CASES if c["expected"])


def _case(case_id: str) -> dict[str, Any]:
    return next(c for c in CASES if c["id"] == case_id)


def test_confidence_stays_in_its_label_band_and_expiry_follows_the_label() -> None:
    for case in CASES:
        for correlation in correlate(*pair(case), now=NOW):
            low, high = LABEL_BANDS[correlation.label]
            assert low <= float(correlation.confidence) <= high
            assert correlation.expires_at - correlation.evaluated_at == LABEL_TTL[correlation.label]


def test_explanations_only_speak_of_cause_when_a_source_documents_it() -> None:
    causal = re.compile(r"\b(caused|because|due to|led to|resulted in|triggered)\b", re.I)
    for case in CASES:
        for correlation in correlate(*pair(case), now=NOW):
            if correlation.label is CorrelationLabel.DIRECTLY_DOCUMENTED:
                continue
            assert not causal.search(correlation.explanation), correlation.explanation
            assert "not a" in correlation.explanation or "hypothesis" in correlation.explanation


def test_documented_correlation_quotes_the_source_sentence() -> None:
    driver, exposed = pair(_case("quake-outage-documented"))
    (correlation,) = correlate(driver, exposed, now=NOW)
    excerpt = correlation.evidence["attribution_excerpt"]
    assert isinstance(excerpt, str) and "due to the earthquake" in excerpt
    assert correlation.evidence["attribution_record_id"] == str(exposed.texts[0][0])
    assert excerpt in correlation.explanation


def test_reversed_order_is_not_a_correlation() -> None:
    """The outage is not a driver of the earthquake: rules run one way only."""
    driver, exposed = pair(_case("quake-telecom-potential"))
    rule = next(r for r in RULES if r.relation_type is RelationType.INFRASTRUCTURE_DISRUPTION)
    assert evaluate(rule, exposed, driver, now=NOW) is None
    assert evaluate(rule, driver, exposed, now=NOW) is not None


def test_a_long_hazard_extends_the_window_from_its_end() -> None:
    case = _case("fp-outside-window")  # outage ten days after the quake began
    driver, exposed = pair(case)
    lasting = Subject(
        digest=EventDigest(
            **{
                **{f: getattr(driver.digest, f) for f in driver.digest.__slots__},
                "occurred_until": T0 + timedelta(days=5),
            }
        ),
        texts=driver.texts,
    )
    (correlation,) = correlate(lasting, exposed, now=NOW)
    assert correlation.label is CorrelationLabel.POTENTIAL_ASSOCIATION


def test_attribution_finds_causal_phrases_and_denials_but_not_mere_sequence() -> None:
    def make(text: str) -> Subject:
        return subject(
            {"category": "energy", "subcategory": "power-outage", "title": "FIXTURE", "text": text}
        )

    triggers = ("earthquake", "quake")
    found = find_attribution(make("FIXTURE: Lines were knocked out by the strong quake."), triggers)
    assert found is not None and not found.denied
    denied = find_attribution(make("FIXTURE: It was unrelated to the earthquake."), triggers)
    assert denied is not None and denied.denied
    negated = find_attribution(make("FIXTURE: The fault was not due to the quake."), triggers)
    assert negated is not None and negated.denied
    assert find_attribution(make("FIXTURE: Crews worked after the earthquake."), triggers) is None
    assert find_attribution(make("FIXTURE: Earthquakes are common here."), triggers) is None


def test_rules_touching_names_the_role() -> None:
    quake = subject(_case("quake-outage-documented")["driver"]).digest
    outage = subject(_case("quake-outage-documented")["exposed"]).digest
    assert [(r.relation_type, role) for r, role in rules_touching(quake)] == [
        (RelationType.INFRASTRUCTURE_DISRUPTION, "driver")
    ]
    assert (RelationType.INFRASTRUCTURE_DISRUPTION, "exposed") in [
        (r.relation_type, role) for r, role in rules_touching(outage)
    ]


def test_explain_reports_lag_before_the_driver_without_claiming_order() -> None:
    rule = RULES[0]
    from worldnexus.modules.analysis.correlation import Signals

    text = explain(
        rule,
        CorrelationLabel.POTENTIAL_ASSOCIATION,
        Signals(lag_hours=-3.0, proximity="point", distance_km=12.0),
    )
    assert "before the driver's recorded time" in text and "12 km away" in text


def test_stored_evidence_is_read_back_defensively() -> None:
    out = _evidence(
        {
            "lag_hours": 3,
            "distance_km": "far",
            "shared_terms": ["crude oil", 7],
            "attribution_record_id": "not-a-uuid",
            "attribution_excerpt": "",
        }
    )
    assert out.lag_hours == 3.0
    assert out.distance_km is None
    assert out.shared_terms == ["crude oil", "7"]
    assert out.attribution_record_id is None
    assert out.attribution_excerpt is None
