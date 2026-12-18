"""Storing canonical events: round trips, reference resolution, raw-data separation and
the database rules added for the canonical format. All data is synthetic (fixture).
"""

import copy
import uuid
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.fixtures.synthetic_events import (
    FIXTURE_NOW,
    FIXTURE_SOURCE,
    FIXTURE_SOURCE_B,
    RAW_PROVIDER_PAYLOAD,
    SyntheticEvent,
    all_examples,
    example,
)
from tests.integration.db.factories import (
    FIXTURE_TIME,
    content_hash,
    make_category,
    make_country,
    make_event,
    make_source,
)
from tests.integration.db.helpers import violates
from worldnexus.modules.events import (
    TAXONOMY,
    CanonicalEvent,
    UnresolvedReferencesError,
    load_canonical_event,
    parse_canonical_event,
    record_canonical_event,
)
from worldnexus.modules.events.models import Event, EventEvidence, EventStatus
from worldnexus.modules.events.repository import CategoryRepository, EventFilter, EventRepository
from worldnexus.modules.sources.models import RecordStatus, Source, SourceRecord
from worldnexus.modules.sources.repository import RecordUpsert, SourceRecordRepository

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


def _canonical(data: SyntheticEvent) -> CanonicalEvent:
    result = parse_canonical_event(data, now=FIXTURE_NOW)
    assert isinstance(result, CanonicalEvent), result
    return result


async def _source(session: AsyncSession, slug: str) -> Source:
    existing = await session.scalar(select(Source).where(Source.slug == slug))
    return existing or await make_source(session, slug=slug)


async def _store_records(
    session: AsyncSession,
    data: SyntheticEvent,
    *,
    status: RecordStatus = RecordStatus.VALID,
) -> dict[tuple[str, str], SourceRecord]:
    """Store a raw synthetic payload for each record the event cites."""
    stored: dict[tuple[str, str], SourceRecord] = {}
    for ref in data["source_records"]:
        source = await _source(session, ref["source_slug"])
        payload = {**RAW_PROVIDER_PAYLOAD, "id": ref["external_id"]}
        record, _ = await SourceRecordRepository(session).upsert(
            RecordUpsert(
                source_id=source.id,
                external_id=ref["external_id"],
                fetched_at=FIXTURE_TIME,
                content_hash=content_hash(payload),
                payload=payload,
                status=status,
                validation_errors=[{"field": "x", "message": "fixture"}]
                if status is RecordStatus.QUARANTINED
                else None,
            )
        )
        stored[(ref["source_slug"], ref["external_id"])] = record
    return stored


async def _store_countries(session: AsyncSession, data: SyntheticEvent) -> None:
    codes = {data.get("country_code")} | {e.get("country_code") for e in data.get("entities", [])}
    for code in sorted(c for c in codes if c):
        await make_country(session, code[1])


async def _event_count(session: AsyncSession) -> int:
    return int(await session.scalar(select(func.count()).select_from(Event)) or 0)


# --- taxonomy ---------------------------------------------------------------------


async def test_migration_seeds_exactly_the_code_taxonomy(session: AsyncSession) -> None:
    categories = await CategoryRepository(session).list_all()
    by_id = {c.id: c for c in categories}
    seeded = {
        (c.slug, by_id[c.parent_id].slug if c.parent_id else None, c.name) for c in categories
    }
    expected: set[tuple[str, str | None, str]] = {
        (d.code.value, None, d.name) for d in TAXONOMY.values()
    }
    expected |= {
        (slug, d.code.value, name)
        for d in TAXONOMY.values()
        for slug, name in d.subcategories.items()
    }
    assert seeded == expected


# --- round trip -------------------------------------------------------------------


@pytest.mark.parametrize("category", sorted(all_examples()))
async def test_record_and_load_round_trip(session: AsyncSession, category: str) -> None:
    data = example(category)
    await _store_records(session, data)
    await _store_countries(session, data)
    canonical = _canonical(data)

    event = await record_canonical_event(session, canonical)
    loaded = await load_canonical_event(session, event.id)

    assert loaded is not None
    assert loaded.id == event.id
    assert loaded.model_copy(update={"id": None}) == canonical


async def test_load_missing_event_returns_none(session: AsyncSession) -> None:
    assert await load_canonical_event(session, uuid.uuid4()) is None


async def test_entities_are_reused_not_duplicated(session: AsyncSession) -> None:
    first, second = example("finance"), example("finance")
    second["source_records"][0]["external_id"] = "fixture-cb-press-2026-02"
    for data in (first, second):
        await _store_records(session, data)
    await _store_countries(session, first)
    a = await record_canonical_event(session, _canonical(first))
    b = await record_canonical_event(session, _canonical(second))
    events = EventRepository(session)
    links_a = (await events.get_with_details(a.id)).entity_links  # type: ignore[union-attr]
    links_b = (await events.get_with_details(b.id)).entity_links  # type: ignore[union-attr]
    assert links_a[0].entity_id == links_b[0].entity_id


# --- raw provider data stays separate ---------------------------------------------------


async def test_raw_payload_is_untouched_by_normalization(session: AsyncSession) -> None:
    data = example("natural-disaster")
    records = await _store_records(session, data)
    await _store_countries(session, data)
    origin = records[(FIXTURE_SOURCE, "fixture-eq-0001")]
    before = copy.deepcopy(origin.payload)

    event = await record_canonical_event(session, _canonical(data))

    await session.refresh(origin)
    assert origin.payload == before
    assert isinstance(origin.payload, dict)
    assert origin.payload["properties"]["mag"] == 5.8
    # The normalized event points at the record instead of copying it.
    linked = await EventRepository(session).find_by_source_record(origin.id)
    assert [e.id for e in linked] == [event.id]
    assert "properties" not in event.attributes


# --- unresolved references -----------------------------------------------------------


async def test_unknown_country_and_record_are_reported_and_nothing_is_written(
    session: AsyncSession,
) -> None:
    data = example("natural-disaster")
    records = await _store_records(session, data)
    del records  # the corroborating record below is never stored
    data["source_records"].append(
        {"source_slug": FIXTURE_SOURCE_B, "external_id": "fixture-never-stored", "role": "update"}
    )
    before = await _event_count(session)

    with pytest.raises(UnresolvedReferencesError) as caught:
        await record_canonical_event(session, _canonical(data))

    missing = {(m.kind, m.value) for m in caught.value.missing}
    assert missing == {
        ("country", "XA"),
        ("source_record", f"{FIXTURE_SOURCE_B}/fixture-never-stored"),
    }
    assert await _event_count(session) == before


async def test_quarantined_record_cannot_back_an_event(session: AsyncSession) -> None:
    data = example("maritime")
    await _store_records(session, data, status=RecordStatus.QUARANTINED)
    with pytest.raises(UnresolvedReferencesError) as caught:
        await record_canonical_event(session, _canonical(data))
    assert [m.reason for m in caught.value.missing] == ["unknown or quarantined"]


async def test_recording_an_event_that_has_an_id_is_refused(session: AsyncSession) -> None:
    canonical = _canonical(example("maritime")).model_copy(update={"id": uuid.uuid4()})
    with pytest.raises(ValueError, match="already has an id"):
        await record_canonical_event(session, canonical)


# --- listings ---------------------------------------------------------------------------


async def test_resolved_events_are_listed_and_retracted_hidden(session: AsyncSession) -> None:
    category = await make_category(session)
    resolved = await make_event(session, category=category, status=EventStatus.RESOLVED)
    retracted = await make_event(session, category=category, status=EventStatus.RETRACTED)
    listed = await EventRepository(session).list_by_time(EventFilter(category_id=category.id))
    assert [e.id for e in listed] == [resolved.id]
    everything = await EventRepository(session).list_by_time(
        EventFilter(category_id=category.id, include_retracted=True)
    )
    assert {e.id for e in everything} == {resolved.id, retracted.id}


# --- database rules -----------------------------------------------------------------------


async def _category_id(session: AsyncSession, slug: str) -> uuid.UUID:
    category = await CategoryRepository(session).get_by_slug(slug)
    assert category is not None
    return category.id


async def _insert_event(session: AsyncSession, **values: Any) -> None:  # Any: SQL params
    row = {
        "category_id": await _category_id(session, "natural-disaster"),
        "title": "FIXTURE: raw insert",
        "occurred_at": FIXTURE_TIME,
        **values,
    }
    columns = ", ".join(row)
    params = ", ".join(f":{name}" for name in row)
    await session.execute(
        text(f"INSERT INTO events_event ({columns}) VALUES ({params})"),  # noqa: S608 - test-controlled
        row,
    )


async def test_subcategory_must_belong_to_category(session: AsyncSession) -> None:
    async with violates(session, "fk_events_event_subcategory_id"):
        await _insert_event(session, subcategory_id=await _category_id(session, "tornado"))


async def test_subcategory_of_its_category_is_accepted(session: AsyncSession) -> None:
    await _insert_event(session, subcategory_id=await _category_id(session, "earthquake"))


async def test_resolved_status_accepted_unknown_status_rejected(session: AsyncSession) -> None:
    await _insert_event(session, status="resolved")
    async with violates(session, "ck_events_event_status"):
        await _insert_event(session, status="closed")


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        (
            {"severity_normalized": "0.9", "severity_level": "minor"},
            "ck_events_event_severity_level_matches_score",
        ),
        (
            {"severity_normalized": "0.1", "severity_level": "unknown"},
            "ck_events_event_severity_level_matches_score",
        ),
        ({"severity_level": "critical"}, "ck_events_event_severity_level"),
        (
            {"first_seen_at": FIXTURE_TIME, "last_updated_at": FIXTURE_TIME - timedelta(seconds=1)},
            "ck_events_event_updated_after_first_seen",
        ),
        ({"confidence_score": "0.5"}, "ck_events_event_confidence_complete"),
        (
            {
                "confidence_score": "0.9",
                "confidence_level": "low",
                "confidence_method": "rule",
                "confidence_assessed_at": FIXTURE_TIME,
            },
            "ck_events_event_confidence_level_matches_score",
        ),
        (
            {
                "confidence_score": "0.9",
                "confidence_level": "high",
                "confidence_method": "ai",
                "confidence_assessed_at": FIXTURE_TIME,
            },
            "ck_events_event_ai_confidence_names_model",
        ),
        ({"confidence_rationale": "orphan"}, "ck_events_event_confidence_details_need_score"),
        (
            {
                "confidence_score": "1.5",
                "confidence_level": "high",
                "confidence_method": "rule",
                "confidence_assessed_at": FIXTURE_TIME,
            },
            "ck_events_event_confidence_score_range",
        ),
    ],
)
async def test_event_rules(
    session: AsyncSession,
    values: dict[str, Any],  # Any: SQL params
    constraint: str,
) -> None:
    async with violates(session, constraint):
        await _insert_event(session, **values)


async def test_valid_severity_and_confidence_accepted(session: AsyncSession) -> None:
    await _insert_event(
        session,
        severity_normalized="0.25",
        severity_level="moderate",
        confidence_score="0.75",
        confidence_level="high",
        confidence_method="ai",
        confidence_model_name="fixture-model",
        confidence_assessed_at=FIXTURE_TIME,
    )


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"uri": "ftp://example.org/x"}, "ck_events_event_evidence_uri_http"),
        ({"content_hash": "abc"}, "ck_events_event_evidence_content_hash_sha256"),
        ({"title": "  "}, "ck_events_event_evidence_title_text"),
        ({"kind": "rumour"}, "ck_events_event_evidence_kind"),
    ],
)
async def test_evidence_rules(
    session: AsyncSession,
    values: dict[str, Any],  # Any: SQL params
    constraint: str,
) -> None:
    event = await make_event(session)
    row = {"event_id": event.id, "kind": "web_page", "uri": "https://example.org/f", **values}
    columns = ", ".join(row)
    params = ", ".join(f":{name}" for name in row)
    async with violates(session, constraint):
        await session.execute(
            text(f"INSERT INTO events_event_evidence ({columns}) VALUES ({params})"),  # noqa: S608
            row,
        )


async def test_evidence_uri_unique_per_event_and_deleted_with_it(session: AsyncSession) -> None:
    event = await make_event(session)
    repository = EventRepository(session)
    await repository.add_evidence(
        EventEvidence(event_id=event.id, kind="web_page", uri="https://example.org/f")
    )
    async with violates(session, "uq_events_event_evidence_uri"):
        session.add(EventEvidence(event_id=event.id, kind="image", uri="https://example.org/f"))
    await repository.delete(event)
    remaining = await session.scalar(select(func.count()).select_from(EventEvidence))
    assert remaining == 0


async def test_category_in_use_as_subcategory_cannot_be_deleted(session: AsyncSession) -> None:
    await _insert_event(session, subcategory_id=await _category_id(session, "earthquake"))
    async with violates(session, "fk_events_event_subcategory_id"):
        await session.execute(text("DELETE FROM events_category WHERE slug = 'earthquake'"))
