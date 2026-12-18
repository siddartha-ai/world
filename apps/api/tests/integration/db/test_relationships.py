"""ORM relationships and ON DELETE behaviour (CASCADE, RESTRICT, SET NULL)."""

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.integration.db.factories import (
    FIXTURE_TIME,
    make_category,
    make_country,
    make_event,
    make_record,
    make_source,
)
from tests.integration.db.helpers import violates
from worldnexus.modules.analysis.models import (
    Claim,
    ClaimEvidence,
    EventSummary,
    EvidenceStance,
    Producer,
)
from worldnexus.modules.analysis.repository import ClaimRepository
from worldnexus.modules.events.models import (
    Entity,
    EntityRole,
    EntityType,
    EventCategory,
    EventEntity,
    EventLocation,
    EventRelationship,
    EventSource,
    LocationPrecision,
    LocationRole,
    RelationshipMethod,
    RelationshipType,
)
from worldnexus.modules.events.repository import EntityRepository, EventRepository
from worldnexus.modules.sources.repository import IngestionRunRepository, SourceRecordRepository

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_event_details_load_category_locations_sources_entities(
    session: AsyncSession,
) -> None:
    source = await make_source(session)
    record = await make_record(session, source)
    event = await make_event(session, lat=1.0, lon=2.0, record=record)
    entity = Entity(entity_type=EntityType.PERSON, name="Fixture person")
    session.add(entity)
    await session.flush()
    await EntityRepository(session).link_to_event(
        EventEntity(
            event_id=event.id,
            entity_id=entity.id,
            role=EntityRole.AFFECTED,
            source_record_id=record.id,
        )
    )
    session.expunge_all()

    loaded = await EventRepository(session).get_with_details(event.id)
    assert loaded is not None
    assert loaded.category.name == "Fixture category"
    assert [loc.is_primary for loc in loaded.locations] == [True]
    assert [link.source_record_id for link in loaded.sources] == [record.id]
    assert [link.entity.name for link in loaded.entity_links] == ["Fixture person"]


async def test_category_tree(session: AsyncSession) -> None:
    parent = await make_category(session, slug="fixture-parent")
    child = await make_category(session, slug="fixture-child", parent_id=parent.id)
    session.expunge_all()
    loaded = await session.scalar(select(EventCategory).where(EventCategory.id == child.id))
    assert loaded is not None
    parent_loaded = await session.get(EventCategory, parent.id)
    assert parent_loaded is not None
    assert loaded.parent_id == parent_loaded.id


async def test_relationships_are_visible_from_both_events(session: AsyncSession) -> None:
    a = await make_event(session, title="Fixture A")
    b = await make_event(session, title="Fixture B")
    session.add(
        EventRelationship(
            from_event_id=b.id,
            to_event_id=a.id,
            relationship_type=RelationshipType.CAUSED_BY,
            method=RelationshipMethod.RULE,
        )
    )
    await session.flush()
    repository = EventRepository(session)
    for event_id in (a.id, b.id):
        [relationship] = await repository.related(event_id)
        assert relationship.from_event.title == "Fixture B"
        assert relationship.to_event.title == "Fixture A"


async def test_deleting_event_cascades_to_dependents(session: AsyncSession) -> None:
    source = await make_source(session)
    record = await make_record(session, source)
    event = await make_event(session, lat=0.0, lon=0.0, record=record)
    other = await make_event(session)
    entity = Entity(entity_type=EntityType.GROUP, name="Fixture group")
    session.add(entity)
    await session.flush()
    summary = EventSummary(
        event_id=event.id,
        language="en",
        summary_text="Fixture.",
        producer=Producer.HUMAN,
        generated_at=FIXTURE_TIME,
    )
    session.add_all(
        [
            EventEntity(event_id=event.id, entity_id=entity.id, role=EntityRole.MENTIONED),
            EventRelationship(
                from_event_id=other.id,
                to_event_id=event.id,
                relationship_type=RelationshipType.RELATED_TO,
                method=RelationshipMethod.MANUAL,
            ),
            summary,
        ]
    )
    await session.flush()
    claim = Claim(event_id=event.id, statement="Fixture claim.", producer=Producer.HUMAN)
    session.add(claim)
    await session.flush()
    await ClaimRepository(session).add_evidence(
        ClaimEvidence(claim_id=claim.id, source_record_id=record.id, stance=EvidenceStance.CONTEXT)
    )

    await session.execute(text("DELETE FROM events_event WHERE id = :id"), {"id": event.id})

    for table in (
        "events_event_location",
        "events_event_source",
        "events_event_entity",
        "analysis_event_summary",
        "analysis_claim",
    ):
        remaining = await session.scalar(
            text(f"SELECT count(*) FROM {table} WHERE event_id = :id"),  # noqa: S608 - fixed names
            {"id": event.id},
        )
        assert remaining == 0, table
    assert (
        await session.scalar(
            text("SELECT count(*) FROM events_event_relationship WHERE to_event_id = :id"),
            {"id": event.id},
        )
        == 0
    )
    assert (
        await session.scalar(
            text("SELECT count(*) FROM analysis_claim_evidence WHERE claim_id = :id"),
            {"id": claim.id},
        )
        == 0
    )
    # Things the event merely pointed at survive.
    assert await session.get(Entity, entity.id) is not None
    assert await SourceRecordRepository(session).get(record.id) is not None


async def test_orm_delete_of_event_removes_children(session: AsyncSession) -> None:
    event = await make_event(session, lat=5.0, lon=5.0)
    await EventRepository(session).delete(event)
    remaining = await session.scalar(
        select(EventLocation).where(EventLocation.event_id == event.id)
    )
    assert remaining is None


async def test_cited_source_record_cannot_be_deleted(session: AsyncSession) -> None:
    source = await make_source(session)
    record = await make_record(session, source)
    await make_event(session, record=record)
    async with violates(session, "fk_events_event_source_source_record_id"):
        await session.execute(
            text("DELETE FROM sources_source_record WHERE id = :id"), {"id": record.id}
        )


async def test_evidence_record_cannot_be_deleted(session: AsyncSession) -> None:
    source = await make_source(session)
    record = await make_record(session, source)
    event = await make_event(session)
    claim = Claim(event_id=event.id, statement="Fixture claim.", producer=Producer.HUMAN)
    session.add(claim)
    await session.flush()
    session.add(
        ClaimEvidence(claim_id=claim.id, source_record_id=record.id, stance=EvidenceStance.SUPPORTS)
    )
    await session.flush()
    async with violates(session, "fk_analysis_claim_evidence_source_record_id"):
        await session.execute(
            text("DELETE FROM sources_source_record WHERE id = :id"), {"id": record.id}
        )


async def test_source_with_records_cannot_be_deleted(session: AsyncSession) -> None:
    source = await make_source(session)
    await make_record(session, source)
    async with violates(session, "fk_sources_source_record_source_id"):
        await session.execute(text("DELETE FROM sources_source WHERE id = :id"), {"id": source.id})


async def test_category_in_use_cannot_be_deleted(session: AsyncSession) -> None:
    category = await make_category(session)
    await make_event(session, category=category)
    async with violates(session, "fk_events_event_category_id"):
        await session.execute(
            text("DELETE FROM events_category WHERE id = :id"), {"id": category.id}
        )


async def test_deleting_country_nulls_references(session: AsyncSession) -> None:
    country = await make_country(session, "B")
    event = await make_event(session)
    location = await EventRepository(session).add_location(
        event,
        lat=1.0,
        lon=1.0,
        precision=LocationPrecision.COUNTRY,
        role=LocationRole.AFFECTED,
        country_id=country.id,
    )
    entity = Entity(entity_type=EntityType.ORGANIZATION, name="Fixture", country_id=country.id)
    session.add(entity)
    await session.flush()
    await session.execute(text("DELETE FROM geo_country WHERE id = :id"), {"id": country.id})
    await session.refresh(location)
    await session.refresh(entity)
    assert location.country_id is None
    assert entity.country_id is None


async def test_deleting_run_keeps_records(session: AsyncSession) -> None:
    source = await make_source(session)
    run = await IngestionRunRepository(session).start(source_id=source.id)
    record = await make_record(session, source)
    record.ingestion_run_id = run.id
    await session.flush()
    await session.execute(text("DELETE FROM sources_ingestion_run WHERE id = :id"), {"id": run.id})
    await session.refresh(record)
    assert record.ingestion_run_id is None


async def test_deleting_summary_keeps_its_claims(session: AsyncSession) -> None:
    event = await make_event(session)
    summary = EventSummary(
        event_id=event.id,
        language="en",
        summary_text="Fixture.",
        producer=Producer.HUMAN,
        generated_at=FIXTURE_TIME,
    )
    session.add(summary)
    await session.flush()
    claim = Claim(
        event_id=event.id, summary_id=summary.id, statement="Fixture.", producer=Producer.HUMAN
    )
    session.add(claim)
    await session.flush()
    await session.execute(
        text("DELETE FROM analysis_event_summary WHERE id = :id"), {"id": summary.id}
    )
    await session.refresh(claim)
    assert claim.summary_id is None


async def test_deleting_entity_removes_its_links(session: AsyncSession) -> None:
    event = await make_event(session)
    entity = Entity(entity_type=EntityType.PRODUCT, name="Fixture product")
    session.add(entity)
    await session.flush()
    session.add(EventEntity(event_id=event.id, entity_id=entity.id, role=EntityRole.TARGET))
    await session.flush()
    await session.execute(text("DELETE FROM events_entity WHERE id = :id"), {"id": entity.id})
    links = await session.scalar(select(EventSource).where(EventSource.event_id == event.id))
    assert links is None
    assert await EntityRepository(session).list_for_event(event.id) == []
