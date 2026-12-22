"""Validation rules of the canonical event format, on synthetic test data only."""

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from tests.fixtures.synthetic_events import (
    FIXTURE_NOW,
    FIXTURE_SOURCE,
    SyntheticEvent,
    all_examples,
    example,
)
from worldnexus.modules.events import (
    CANONICAL_SCHEMA_VERSION,
    CanonicalEvent,
    CanonicalRuleCode,
    CategoryCode,
    ValidationIssue,
    parse_canonical_event,
)
from worldnexus.modules.events.models import EventStatus, SeverityLevel


def _parse(data: SyntheticEvent) -> CanonicalEvent:
    result = parse_canonical_event(data, now=FIXTURE_NOW)
    assert isinstance(result, CanonicalEvent), result
    return result


def _issues(data: SyntheticEvent) -> list[ValidationIssue]:
    result = parse_canonical_event(data, now=FIXTURE_NOW)
    assert isinstance(result, list), "expected the record to be rejected"
    return result


def _codes(data: SyntheticEvent) -> set[str]:
    return {issue.code for issue in _issues(data)}


# --- valid records ---------------------------------------------------------------


@pytest.mark.parametrize("category", sorted(all_examples()))
def test_every_synthetic_example_is_valid(category: str) -> None:
    event = _parse(example(category))
    assert event.category == CategoryCode(category)
    assert event.schema_version == CANONICAL_SCHEMA_VERSION
    assert event.title.startswith("FIXTURE:")
    assert event.id is None


def test_examples_cover_every_category() -> None:
    assert set(all_examples()) == {code.value for code in CategoryCode}


def test_timestamps_are_normalized_to_utc() -> None:
    event = _parse(example("geopolitics"))  # occurred_at is given at +02:00
    assert event.occurred_at == datetime(2026, 1, 11, 5, 0, tzinfo=UTC)
    assert event.occurred_at.utcoffset() is not None
    assert event.occurred_at.tzinfo is UTC


def test_text_is_cleaned_not_rewritten() -> None:
    data = example("maritime")
    data["title"] = "  FIXTURE:\tvessel \x00aground\n near\x91   port\x9f  "
    data["description"] = "   "
    event = _parse(data)
    assert event.title == "FIXTURE: vessel aground near port"
    assert event.description is None


def test_missing_optional_fields_are_reported() -> None:
    event = _parse(example("maritime"))
    assert set(event.missing_optional_fields) == {
        "description",
        "occurred_until",
        "country_code",
        "confidence",
        "severity",
        "evidence",
    }
    assert "missing_optional_fields" in event.model_dump()


def test_minimal_record_defaults() -> None:
    event = _parse(
        {
            "title": "FIXTURE: minimal",
            "category": "energy",
            "occurred_at": "2026-01-01T00:00:00Z",
            "first_seen_at": "2026-01-01T00:00:00Z",
            "last_updated_at": "2026-01-01T00:00:00Z",
            "source_records": [
                {"source_slug": FIXTURE_SOURCE, "external_id": "fixture-1", "role": "origin"}
            ],
        }
    )
    assert event.status is EventStatus.ACTIVE
    assert event.severity.level is SeverityLevel.UNKNOWN
    assert event.entities == [] and event.evidence == [] and event.attributes == {}


def test_future_occurrence_is_allowed_for_scheduled_events() -> None:
    event = _parse(example("aviation"))
    assert event.occurred_at > FIXTURE_NOW


def test_json_round_trip_is_lossless() -> None:
    event = _parse(example("natural-disaster"))
    again = CanonicalEvent.model_validate_json(
        event.model_dump_json(exclude={"missing_optional_fields"}),
        context={"now": FIXTURE_NOW},
    )
    assert again == event


def test_events_are_immutable() -> None:
    event = _parse(example("energy"))
    with pytest.raises(ValidationError):
        event.title = "changed"  # type: ignore[misc]


# --- incomplete records ------------------------------------------------------------


@pytest.mark.parametrize(
    "field", ["title", "category", "occurred_at", "first_seen_at", "last_updated_at"]
)
def test_required_fields(field: str) -> None:
    data = example("energy")
    del data[field]
    issues = _issues(data)
    assert [(i.field, i.code) for i in issues] == [(field, "missing")]


def test_source_records_required() -> None:
    data = example("energy")
    del data["source_records"]
    assert _codes(data) == {"missing"}
    data["source_records"] = []
    assert _codes(data) == {CanonicalRuleCode.NO_SOURCE_RECORDS}


def test_blank_title_rejected() -> None:
    data = example("energy")
    data["title"] = " \t\n "
    assert _codes(data) == {CanonicalRuleCode.BLANK_TEXT}


def test_naive_timestamp_rejected() -> None:
    data = example("energy")
    data["first_seen_at"] = "2026-01-18T18:45:00"
    assert _codes(data) == {"timezone_aware"}


def test_unknown_fields_rejected() -> None:
    data = example("energy")
    data["magnitude"] = 5
    assert _codes(data) == {"extra_forbidden"}


def test_country_precision_needs_country() -> None:
    data = example("energy")
    data["location"]["precision"] = "country"
    del data["country_code"]
    assert _codes(data) == {CanonicalRuleCode.COUNTRY_PRECISION_WITHOUT_COUNTRY}


# --- inconsistent records -----------------------------------------------------------


Mutation = Callable[[SyntheticEvent], None]


def _set(path: str, value: Any) -> Mutation:  # Any: arbitrary JSON test value
    def mutate(data: SyntheticEvent) -> None:
        *parents, leaf = path.split(".")
        target = data
        for part in parents:
            target = target[int(part)] if isinstance(target, list) else target[part]
        target[leaf] = value

    return mutate


INCONSISTENT: list[tuple[str, Mutation, str]] = [
    (
        "subcategory from another category",
        _set("subcategory", "tornado"),
        CanonicalRuleCode.SUBCATEGORY_NOT_IN_CATEGORY,
    ),
    (
        "subcategory not in taxonomy",
        _set("subcategory", "meteor-strike"),
        CanonicalRuleCode.SUBCATEGORY_NOT_IN_CATEGORY,
    ),
    ("unknown category", _set("category", "sports"), "enum"),
    (
        "occurred_until before occurred_at",
        _set("occurred_until", "2026-01-14T03:00:00Z"),
        CanonicalRuleCode.PERIOD_REVERSED,
    ),
    (
        "last update before first seen",
        _set("last_updated_at", "2026-01-14T03:00:00Z"),
        CanonicalRuleCode.LAST_UPDATED_BEFORE_FIRST_SEEN,
    ),
    (
        "first seen in the future",
        _set("first_seen_at", "2026-02-01T00:00:00Z"),
        CanonicalRuleCode.TIMESTAMP_IN_FUTURE,
    ),
    (
        "resolved but ends in the future",
        lambda d: d.update(status="resolved", occurred_until="2026-03-01T00:00:00Z"),
        CanonicalRuleCode.RESOLVED_BEFORE_END,
    ),
    (
        "severity level does not match score",
        _set("severity.level", "minor"),
        CanonicalRuleCode.SEVERITY_LEVEL_MISMATCH,
    ),
    (
        "unknown severity with a score",
        _set("severity.level", "unknown"),
        CanonicalRuleCode.SEVERITY_LEVEL_MISMATCH,
    ),
    (
        "severity unit without value",
        lambda d: d["severity"].pop("native_value"),
        CanonicalRuleCode.SEVERITY_UNIT_WITHOUT_VALUE,
    ),
    ("severity score above 1", _set("severity.score", "1.2"), "less_than_equal"),
    (
        "confidence level does not match score",
        _set("confidence.level", "low"),
        CanonicalRuleCode.CONFIDENCE_LEVEL_MISMATCH,
    ),
    (
        "AI confidence without model",
        _set("confidence.method", "ai"),
        CanonicalRuleCode.AI_CONFIDENCE_WITHOUT_MODEL,
    ),
    ("latitude out of range", _set("location.lat", 91), "less_than_equal"),
    ("longitude out of range", _set("location.lon", -180.5), "greater_than_equal"),
    ("NaN coordinate", _set("location.lat", float("nan")), "finite_number"),
    ("lowercase country code", _set("country_code", "xa"), "string_pattern_mismatch"),
    (
        "two origin records",
        _set("source_records.1.role", "origin"),
        CanonicalRuleCode.ORIGIN_COUNT,
    ),
    (
        "no origin record",
        _set("source_records.0.role", "corroborating"),
        CanonicalRuleCode.ORIGIN_COUNT,
    ),
    (
        "same record twice",
        _set("source_records.1.external_id", "fixture-eq-0001"),
        CanonicalRuleCode.DUPLICATE_SOURCE_RECORD,
    ),
    (
        "evidence cites a record the event does not list",
        _set("evidence.0.from_record.external_id", "fixture-unlisted"),
        CanonicalRuleCode.UNKNOWN_SOURCE_RECORD_REFERENCE,
    ),
    (
        "evidence URI is not http(s)",
        _set("evidence.0.uri", "javascript:alert(1)"),
        CanonicalRuleCode.UNSAFE_URI,
    ),
    (
        "evidence URI carries credentials",
        _set("evidence.0.uri", "https://user:secret@example.org/x"),
        CanonicalRuleCode.UNSAFE_URI,
    ),
    (
        "duplicate evidence",
        lambda d: d["evidence"].append(dict(d["evidence"][0])),
        CanonicalRuleCode.DUPLICATE_EVIDENCE,
    ),
    ("bad content hash", _set("evidence.0.content_hash", "XYZ"), "string_pattern_mismatch"),
]


@pytest.mark.parametrize(
    ("mutate", "code"),
    [(mutate, code) for _, mutate, code in INCONSISTENT],
    ids=[name for name, _, _ in INCONSISTENT],
)
def test_inconsistent_records_rejected(mutate: Mutation, code: str) -> None:
    data = example("natural-disaster")
    mutate(data)
    assert code in _codes(data)


def test_duplicate_entity_with_same_role_rejected() -> None:
    data = example("cybersecurity")
    duplicate = dict(data["entities"][0])
    duplicate["name"] = duplicate["name"].upper()  # same entity, different case
    data["entities"].append(duplicate)
    assert _codes(data) == {CanonicalRuleCode.DUPLICATE_ENTITY}


def test_same_entity_in_two_roles_is_fine() -> None:
    data = example("cybersecurity")
    data["entities"].append({**data["entities"][0], "role": "target"})
    assert len(_parse(data).entities) == 3


def test_entity_mention_must_cite_listed_record() -> None:
    data = example("finance")
    data["entities"][0]["mentioned_in"] = {"source_slug": "fixture-x", "external_id": "nope"}
    assert _codes(data) == {CanonicalRuleCode.UNKNOWN_SOURCE_RECORD_REFERENCE}


@pytest.mark.parametrize(
    ("score", "level"),
    [
        ("0", "minor"),
        ("0.2499", "minor"),
        ("0.25", "moderate"),
        ("0.5", "severe"),
        ("0.75", "extreme"),
        ("1", "extreme"),
    ],
)
def test_severity_band_edges(score: str, level: str) -> None:
    data = example("technology")
    data["severity"] = {"score": score, "level": level}
    assert _parse(data).severity.score == Decimal(score)


@pytest.mark.parametrize(
    ("score", "level"), [("0.3999", "low"), ("0.4", "medium"), ("0.75", "high")]
)
def test_confidence_band_edges(score: str, level: str) -> None:
    data = example("natural-disaster")
    data["confidence"].update(score=score, level=level)
    assert _parse(data).confidence is not None


# --- bounds on untrusted input -------------------------------------------------------


def test_lengths_are_bounded() -> None:
    data = example("energy")
    data["title"] = "FIXTURE: " + "x" * 600
    assert _codes(data) == {"string_too_long"}


def test_list_sizes_are_bounded() -> None:
    data = example("energy")
    data["entities"] = [
        {"name": f"Fixture org {n}", "entity_type": "organization", "role": "mentioned"}
        for n in range(201)
    ]
    assert _codes(data) == {"too_long"}


def test_issues_never_echo_input_values() -> None:
    data = example("energy")
    data["title"] = "x" * 600
    data["country_code"] = "secret-looking-value"
    for issue in _issues(data):
        assert "secret-looking-value" not in issue.message
        assert "x" * 50 not in issue.message


def test_issues_name_nested_fields() -> None:
    data = example("natural-disaster")
    data["location"]["lat"] = 95
    assert [i.field for i in _issues(data)] == ["location.lat"]


def test_default_reference_time_is_the_real_clock() -> None:
    data = example("energy")
    data["first_seen_at"] = data["last_updated_at"] = "2999-01-01T00:00:00Z"
    result = parse_canonical_event(data)  # no `now`: uses datetime.now(UTC)
    assert isinstance(result, list)
    assert {i.code for i in result} == {CanonicalRuleCode.TIMESTAMP_IN_FUTURE}
