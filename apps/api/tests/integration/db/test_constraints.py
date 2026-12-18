"""Database-level integrity: every rule here is enforced by PostgreSQL itself.

Rows are written with plain SQL where the ORM would reject bad input first,
so the tests prove the database (not Python) is the last line of defence.
"""

import uuid
from typing import Any

import pytest
from psycopg import errors as pg_errors
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from tests.integration.db.factories import (
    FIXTURE_TIME,
    content_hash,
    make_category,
    make_event,
    make_record,
    make_source,
)
from tests.integration.db.helpers import violates
from worldnexus.modules.events.models import EventSourceRole, LocationPrecision, LocationRole
from worldnexus.modules.events.repository import EventRepository
from worldnexus.modules.identity.models import User
from worldnexus.modules.sources.models import RunStatus
from worldnexus.modules.sources.repository import IngestionRunRepository, RunCounts

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def _insert(
    session: AsyncSession, table: str, values: dict[str, Any]
) -> None:  # Any: SQL params
    columns = ", ".join(values)
    params = ", ".join(f":{name}" for name in values)
    await session.execute(
        text(f"INSERT INTO {table} ({columns}) VALUES ({params})"),  # noqa: S608 - test-controlled names
        values,
    )


# --- uniqueness -------------------------------------------------------------


async def test_user_email_unique_case_insensitive(session: AsyncSession) -> None:
    session.add(User(email="Fixture@Example.org", display_name="A"))
    await session.flush()
    async with violates(session, "uq_identity_user_email_lower"):
        session.add(User(email="fixture@example.ORG", display_name="B"))


async def test_source_slug_unique(session: AsyncSession) -> None:
    await make_source(session, slug="fixture-dup")
    async with violates(session, "uq_sources_source_slug"):
        await make_source(session, slug="fixture-dup")


async def test_source_record_unique_per_provider_id(session: AsyncSession) -> None:
    source = await make_source(session)
    other = await make_source(session)
    values = {
        "external_id": "fixture-1",
        "fetched_at": FIXTURE_TIME,
        "content_hash": content_hash({}),
        "payload": "{}",
    }
    await _insert(session, "sources_source_record", {"source_id": source.id, **values})
    # The same provider id from a different source is a different record.
    await _insert(session, "sources_source_record", {"source_id": other.id, **values})
    async with violates(session, "uq_sources_source_record_external_id"):
        await _insert(session, "sources_source_record", {"source_id": source.id, **values})


async def test_entity_wikidata_id_unique(session: AsyncSession) -> None:
    row = {"entity_type": "person", "name": "Fixture", "wikidata_id": "Q7"}
    await _insert(session, "events_entity", row)
    async with violates(session, "uq_events_entity_wikidata_id"):
        await _insert(session, "events_entity", row)


async def test_one_primary_location_per_event(session: AsyncSession) -> None:
    event = await make_event(session, lat=0.0, lon=0.0)
    async with violates(session, "uq_events_event_location_primary"):
        await EventRepository(session).add_location(
            event,
            lat=1.0,
            lon=1.0,
            precision=LocationPrecision.CITY,
            role=LocationRole.PRIMARY,
            is_primary=True,
        )
    # Non-primary points are unlimited.
    await EventRepository(session).add_location(
        event, lat=1.0, lon=1.0, precision=LocationPrecision.CITY, role=LocationRole.AFFECTED
    )


async def test_one_origin_record_per_event(session: AsyncSession) -> None:
    source = await make_source(session)
    event = await make_event(session, record=await make_record(session, source))
    second = await make_record(session, source)
    repository = EventRepository(session)
    async with violates(session, "uq_events_event_source_origin"):
        await repository.link_source_record(
            event, source_record_id=second.id, role=EventSourceRole.ORIGIN
        )
    await repository.link_source_record(
        event, source_record_id=second.id, role=EventSourceRole.CORROBORATING
    )
    async with violates(session, "uq_events_event_source_pair"):
        await repository.link_source_record(
            event, source_record_id=second.id, role=EventSourceRole.UPDATE
        )


async def test_relationship_unique_per_type(session: AsyncSession) -> None:
    a, b = await make_event(session), await make_event(session)
    row = {
        "from_event_id": a.id,
        "to_event_id": b.id,
        "relationship_type": "follows",
        "method": "rule",
    }
    await _insert(session, "events_event_relationship", row)
    async with violates(session, "uq_events_event_relationship"):
        await _insert(session, "events_event_relationship", row)


# --- CHECK constraints --------------------------------------------------------


async def test_enum_columns_reject_unknown_values(session: AsyncSession) -> None:
    category = await make_category(session)
    async with violates(session, "ck_events_event_status"):
        await _insert(
            session,
            "events_event",
            {
                "category_id": category.id,
                "title": "Fixture",
                "occurred_at": FIXTURE_TIME,
                "status": "imaginary",
            },
        )


async def test_event_rejects_blank_title(session: AsyncSession) -> None:
    category = await make_category(session)
    async with violates(session, "ck_events_event_title_not_blank"):
        await _insert(
            session,
            "events_event",
            {
                "category_id": category.id,
                "title": "   ",
                "occurred_at": FIXTURE_TIME,
            },
        )


async def test_event_period_must_be_ordered(session: AsyncSession) -> None:
    category = await make_category(session)
    async with violates(session, "ck_events_event_period_ordered"):
        await _insert(
            session,
            "events_event",
            {
                "category_id": category.id,
                "title": "Fixture",
                "occurred_at": FIXTURE_TIME,
                "occurred_until": FIXTURE_TIME.replace(year=2025),
            },
        )


@pytest.mark.parametrize("value", ["1.5", "-0.1"])
async def test_normalized_severity_in_unit_interval(session: AsyncSession, value: str) -> None:
    category = await make_category(session)
    async with violates(session, "ck_events_event_severity_normalized_range"):
        await _insert(
            session,
            "events_event",
            {
                "category_id": category.id,
                "title": "Fixture",
                "occurred_at": FIXTURE_TIME,
                "severity_normalized": value,
            },
        )


async def test_event_attributes_must_be_object(session: AsyncSession) -> None:
    category = await make_category(session)
    async with violates(session, "ck_events_event_attributes_object"):
        await _insert(
            session,
            "events_event",
            {
                "category_id": category.id,
                "title": "Fixture",
                "occurred_at": FIXTURE_TIME,
                "attributes": "[1, 2]",
            },
        )


async def test_event_cannot_relate_to_itself(session: AsyncSession) -> None:
    event = await make_event(session)
    async with violates(session, "ck_events_event_relationship_not_self"):
        await _insert(
            session,
            "events_event_relationship",
            {
                "from_event_id": event.id,
                "to_event_id": event.id,
                "relationship_type": "duplicate_of",
                "method": "manual",
            },
        )


async def test_category_cannot_be_its_own_parent(session: AsyncSession) -> None:
    category = await make_category(session)
    async with violates(session, "ck_events_category_not_own_parent"):
        await session.execute(
            text("UPDATE events_category SET parent_id = id WHERE id = :id"), {"id": category.id}
        )


@pytest.mark.parametrize(
    ("column", "value", "constraint"),
    [
        ("slug", "Not A Slug", "ck_sources_source_slug_format"),
        ("homepage_url", "javascript:alert(1)", "ck_sources_source_homepage_url_http"),
        ("poll_interval_seconds", 0, "ck_sources_source_poll_interval_positive"),
        ("license", " ", "ck_sources_source_license_not_blank"),
    ],
)
async def test_source_field_checks(
    session: AsyncSession, column: str, value: object, constraint: str
) -> None:
    row: dict[str, Any] = {  # Any: SQL params
        "slug": f"fixture-{uuid.uuid4().hex[:8]}",
        "name": "Fixture",
        "kind": "feed",
        "license": "fixture",
        "attribution": "fixture",
    }
    row[column] = value
    async with violates(session, constraint):
        await _insert(session, "sources_source", row)


async def test_enabled_source_needs_host_allowlist(session: AsyncSession) -> None:
    async with violates(session, "ck_sources_source_enabled_needs_hosts"):
        await make_source(session, is_enabled=True)


async def test_quarantined_record_must_carry_errors(session: AsyncSession) -> None:
    source = await make_source(session)
    base = {
        "source_id": source.id,
        "fetched_at": FIXTURE_TIME,
        "content_hash": content_hash({}),
        "payload": "{}",
    }
    async with violates(session, "ck_sources_source_record_quarantine_has_errors"):
        await _insert(
            session,
            "sources_source_record",
            {**base, "external_id": "fixture-q1", "status": "quarantined"},
        )
    async with violates(session, "ck_sources_source_record_quarantine_has_errors"):
        await _insert(
            session,
            "sources_source_record",
            {**base, "external_id": "fixture-q2", "validation_errors": "[]"},
        )
    async with violates(session, "ck_sources_source_record_content_hash_sha256"):
        await _insert(
            session,
            "sources_source_record",
            {**base, "external_id": "fixture-q3", "content_hash": "abc"},
        )


async def test_ingestion_run_state_rules(session: AsyncSession) -> None:
    source = await make_source(session)
    runs = IngestionRunRepository(session)
    run = await runs.start(source_id=source.id)
    async with violates(session, "ck_sources_ingestion_run_failed_has_error"):
        await runs.finish(run, status=RunStatus.FAILED, counts=RunCounts())
    await session.refresh(run)
    async with violates(session, "ck_sources_ingestion_run_counts_within_fetched"):
        await runs.finish(run, status=RunStatus.SUCCEEDED, counts=RunCounts(fetched=1, created=2))
    await session.refresh(run)
    async with violates(session, "ck_sources_ingestion_run_finished_iff_not_running"):
        await session.execute(
            text("UPDATE sources_ingestion_run SET finished_at = now() WHERE id = :id"),
            {"id": run.id},
        )
    with pytest.raises(ValueError, match="terminal"):
        await runs.finish(run, status=RunStatus.RUNNING, counts=RunCounts())


async def test_ai_output_must_name_model_and_prompt(session: AsyncSession) -> None:
    event = await make_event(session)
    async with violates(session, "ck_analysis_event_summary_ai_is_attributed"):
        await _insert(
            session,
            "analysis_event_summary",
            {
                "event_id": event.id,
                "language": "en",
                "summary_text": "Fixture.",
                "producer": "ai",
                "model_name": "fixture-model",
                "generated_at": FIXTURE_TIME,
            },
        )
    async with violates(session, "ck_analysis_claim_ai_is_attributed"):
        await _insert(
            session,
            "analysis_claim",
            {
                "event_id": event.id,
                "statement": "Fixture.",
                "producer": "ai",
            },
        )


async def test_summary_language_tag(session: AsyncSession) -> None:
    event = await make_event(session)
    async with violates(session, "ck_analysis_event_summary_language_tag"):
        await _insert(
            session,
            "analysis_event_summary",
            {
                "event_id": event.id,
                "language": "English",
                "summary_text": "Fixture.",
                "producer": "human",
                "generated_at": FIXTURE_TIME,
            },
        )


@pytest.mark.parametrize(
    ("table", "constraint"),
    [
        ("events_event_entity", "ck_events_event_entity_confidence_range"),
        ("analysis_claim", "ck_analysis_claim_confidence_range"),
    ],
)
async def test_confidence_in_unit_interval(
    session: AsyncSession, table: str, constraint: str
) -> None:
    event = await make_event(session)
    if table == "analysis_claim":
        row: dict[str, Any] = {  # Any: SQL params
            "event_id": event.id,
            "statement": "Fixture.",
            "producer": "human",
        }
    else:
        await _insert(session, "events_entity", {"entity_type": "other", "name": "Fixture"})
        entity_id = await session.scalar(
            text("SELECT id FROM events_entity ORDER BY created_at DESC LIMIT 1")
        )
        row = {"event_id": event.id, "entity_id": entity_id, "role": "actor"}
    async with violates(session, constraint):
        await _insert(session, table, {**row, "confidence": 2})


async def test_country_code_formats(session: AsyncSession) -> None:
    async with violates(session, "ck_geo_country_iso_alpha2_format"):
        await _insert(
            session, "geo_country", {"iso_alpha2": "x1", "iso_alpha3": "XXA", "name": "Fixture"}
        )


async def test_foreign_keys_reject_unknown_parents(session: AsyncSession) -> None:
    async with violates(session, "fk_events_event_category_id"):
        await _insert(
            session,
            "events_event",
            {
                "category_id": uuid.uuid4(),
                "title": "Fixture",
                "occurred_at": FIXTURE_TIME,
            },
        )


async def test_required_columns_are_not_null(session: AsyncSession) -> None:
    category = await make_category(session)
    with pytest.raises(DBAPIError) as caught:
        async with session.begin_nested():
            await _insert(session, "events_event", {"category_id": category.id, "title": "F"})
    assert isinstance(caught.value.orig, pg_errors.NotNullViolation)
