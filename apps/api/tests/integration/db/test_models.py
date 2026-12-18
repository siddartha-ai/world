"""Model creation: database-generated ids and timestamps, defaults, round trips."""

import uuid
from datetime import UTC, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.integration.db.factories import (
    FIXTURE_TIME,
    make_category,
    make_country,
    make_event,
    make_record,
    make_source,
)
from worldnexus.modules.analysis.models import (
    Claim,
    ClaimEvidence,
    ClaimStatus,
    EventSummary,
    EvidenceStance,
    Producer,
)
from worldnexus.modules.events.models import (
    Entity,
    EntityRole,
    EntityType,
    EventEntity,
    EventRelationship,
    EventStatus,
    RelationshipMethod,
    RelationshipType,
)
from worldnexus.modules.identity.models import User, UserRole
from worldnexus.modules.identity.repository import UserRepository
from worldnexus.modules.sources.models import RecordStatus, RunStatus
from worldnexus.modules.sources.repository import IngestionRunRepository, RunCounts

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_ids_are_database_generated_uuid_v7(session: AsyncSession) -> None:
    first = await make_category(session)
    second = await make_category(session)
    assert isinstance(first.id, uuid.UUID)
    assert first.id.version == 7
    assert first.id != second.id


async def test_timestamps_are_utc_and_server_set(session: AsyncSession) -> None:
    user = await UserRepository(session).add(
        User(email="fixture@example.org", display_name="Fixture user")
    )
    assert user.created_at.utcoffset() == timedelta(0)
    assert user.updated_at.utcoffset() == timedelta(0)
    assert user.role is UserRole.VIEWER
    assert user.is_active is True
    timezone = await session.scalar(text("SELECT current_setting('TimeZone')"))
    assert timezone == "UTC"


async def test_updated_at_is_maintained_by_the_database(session: AsyncSession) -> None:
    """The trigger overwrites updated_at on every UPDATE, even one that sets it explicitly."""
    user = await UserRepository(session).add(
        User(email="fixture-trigger@example.org", display_name="Before")
    )
    await session.execute(
        text(
            "UPDATE identity_user SET display_name = 'After',"
            " updated_at = '2000-01-01T00:00:00Z' WHERE id = :id"
        ),
        {"id": user.id},
    )
    stored, transaction_now = (
        await session.execute(
            text("SELECT updated_at, now() FROM identity_user WHERE id = :id"), {"id": user.id}
        )
    ).one()
    assert stored == transaction_now


async def test_orm_update_returns_trigger_value(session: AsyncSession) -> None:
    user = await UserRepository(session).add(
        User(email="fixture-orm@example.org", display_name="Before")
    )
    user.display_name = "After"
    await session.flush()  # eager_defaults: updated_at comes back via RETURNING
    transaction_now = await session.scalar(text("SELECT now()"))
    assert user.updated_at == transaction_now


async def test_every_table_accepts_a_row(session: AsyncSession) -> None:
    """One row in each of the 15 tables, linked the way real data would be."""
    country = await make_country(session)
    source = await make_source(session, allowed_hosts=["example.org"], is_enabled=True)
    runs = IngestionRunRepository(session)
    run = await runs.start(source_id=source.id, task_id="fixture-task")
    record = await make_record(session, source)
    event = await make_event(session, lat=10.0, lon=20.0, record=record)
    other = await make_event(session)
    entity = Entity(
        entity_type=EntityType.ORGANIZATION,
        name="Fixture org",
        wikidata_id="Q1",
        country_id=country.id,
    )
    session.add(entity)
    await session.flush()
    session.add_all(
        [
            EventEntity(event_id=event.id, entity_id=entity.id, role=EntityRole.ACTOR),
            EventRelationship(
                from_event_id=other.id,
                to_event_id=event.id,
                relationship_type=RelationshipType.FOLLOWS,
                method=RelationshipMethod.MANUAL,
            ),
        ]
    )
    summary = EventSummary(
        event_id=event.id,
        language="en",
        summary_text="Fixture summary.",
        producer=Producer.AI,
        model_name="fixture-model",
        prompt_version="v1",
        generated_at=FIXTURE_TIME,
    )
    session.add(summary)
    await session.flush()
    claim = Claim(
        event_id=event.id,
        summary_id=summary.id,
        statement="Fixture claim.",
        producer=Producer.HUMAN,
        confidence=Decimal("0.5"),
    )
    session.add(claim)
    await session.flush()
    session.add(
        ClaimEvidence(
            claim_id=claim.id,
            source_record_id=record.id,
            stance=EvidenceStance.SUPPORTS,
            excerpt="fixture excerpt",
        )
    )
    await session.flush()
    session.add(User(email="all@example.org", display_name="Fixture"))
    await session.flush()
    await runs.finish(run, status=RunStatus.SUCCEEDED, counts=RunCounts(fetched=1, created=1))

    counts = {
        table: await session.scalar(text(f"SELECT count(*) FROM {table}"))  # noqa: S608 - fixed names
        for table in (
            "identity_user",
            "geo_country",
            "sources_source",
            "sources_source_record",
            "sources_ingestion_run",
            "events_category",
            "events_event",
            "events_event_location",
            "events_event_source",
            "events_entity",
            "events_event_entity",
            "events_event_relationship",
            "analysis_event_summary",
            "analysis_claim",
            "analysis_claim_evidence",
        )
    }
    assert all(count and count >= 1 for count in counts.values()), counts
    assert event.status is EventStatus.ACTIVE
    assert event.attributes == {}
    assert record.status is RecordStatus.VALID
    assert claim.status is ClaimStatus.UNVERIFIED
    assert run.finished_at is not None and run.finished_at.tzinfo is not None
    assert run.finished_at.astimezone(UTC) >= run.started_at
