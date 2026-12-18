"""Repository behaviour beyond plain CRUD: upserts, lookups, current-summary handling."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.integration.db.factories import (
    FIXTURE_TIME,
    content_hash,
    make_category,
    make_country,
    make_event,
    make_record,
    make_source,
)
from worldnexus.modules.analysis.models import (
    Claim,
    ClaimEvidence,
    EventSummary,
    EvidenceStance,
    Producer,
)
from worldnexus.modules.analysis.repository import ClaimRepository, EventSummaryRepository
from worldnexus.modules.events.models import Entity, EntityType
from worldnexus.modules.events.repository import (
    CategoryRepository,
    EntityRepository,
    EventFilter,
    EventRepository,
)
from worldnexus.modules.geo.repository import CountryRepository
from worldnexus.modules.identity.models import User
from worldnexus.modules.identity.repository import UserRepository
from worldnexus.modules.sources.models import RecordStatus, RunStatus
from worldnexus.modules.sources.repository import (
    IngestionRunRepository,
    RecordUpsert,
    RunCounts,
    SourceRecordRepository,
    SourceRepository,
)

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_source_record_upsert_is_idempotent(session: AsyncSession) -> None:
    source = await make_source(session)
    repository = SourceRecordRepository(session)
    first_payload = {"fixture": True, "version": 1}
    upsert = RecordUpsert(
        source_id=source.id,
        external_id="fixture-42",
        fetched_at=FIXTURE_TIME,
        content_hash=content_hash(first_payload),
        payload=first_payload,
    )
    created, was_created = await repository.upsert(upsert)
    assert was_created

    second_payload = {"fixture": True, "version": 2}
    updated, was_created = await repository.upsert(
        RecordUpsert(
            source_id=source.id,
            external_id="fixture-42",
            fetched_at=FIXTURE_TIME,
            content_hash=content_hash(second_payload),
            payload=second_payload,
            source_url="https://example.org/fixture-42",
        )
    )
    assert not was_created
    assert updated.id == created.id
    assert updated.payload == second_payload
    assert updated.source_url == "https://example.org/fixture-42"
    found = await repository.get_by_external_id(source_id=source.id, external_id="fixture-42")
    assert found is not None and found.id == created.id


async def test_quarantined_records_are_listed(session: AsyncSession) -> None:
    source = await make_source(session)
    repository = SourceRecordRepository(session)
    await make_record(session, source)
    payload = {"fixture": True, "bad": True}
    await repository.upsert(
        RecordUpsert(
            source_id=source.id,
            external_id="fixture-bad",
            fetched_at=FIXTURE_TIME,
            content_hash=content_hash(payload),
            payload=payload,
            status=RecordStatus.QUARANTINED,
            validation_errors=[{"field": "time", "message": "fixture: missing"}],
        )
    )
    [quarantined] = await repository.list_quarantined(source.id)
    assert quarantined.external_id == "fixture-bad"


async def test_source_lookups(session: AsyncSession) -> None:
    enabled = await make_source(
        session, slug="fixture-on", is_enabled=True, allowed_hosts=["example.org"]
    )
    await make_source(session, slug="fixture-off")
    repository = SourceRepository(session)
    by_slug = await repository.get_by_slug("fixture-on")
    assert by_slug is not None and by_slug.id == enabled.id
    assert enabled.id in [s.id for s in await repository.list_enabled()]
    assert "fixture-off" not in [s.slug for s in await repository.list_enabled()]


async def test_ingestion_run_lifecycle(session: AsyncSession) -> None:
    source = await make_source(session)
    runs = IngestionRunRepository(session)
    run = await runs.start(
        source_id=source.id,
        task_id="fixture-task-1",
        window_start=FIXTURE_TIME,
        window_end=FIXTURE_TIME,
    )
    assert run.status is RunStatus.RUNNING
    await runs.finish(
        run,
        status=RunStatus.PARTIAL,
        counts=RunCounts(fetched=3, created=1, updated=1, quarantined=1),
    )
    latest = await runs.latest_for_source(source.id)
    assert latest is not None and latest.id == run.id
    assert latest.status is RunStatus.PARTIAL
    assert latest.records_quarantined == 1


async def test_user_lookup_by_email_ignores_case(session: AsyncSession) -> None:
    repository = UserRepository(session)
    user = await repository.add(User(email="Fixture.Person@Example.org", display_name="F"))
    found = await repository.get_by_email("  fixture.person@EXAMPLE.org ")
    assert found is not None and found.id == user.id
    assert user.id in [u.id for u in await repository.list_active()]


async def test_country_lookup_by_either_code(session: AsyncSession) -> None:
    country = await make_country(session, "C")
    repository = CountryRepository(session)
    for code in ("xc", "XXC"):
        found = await repository.get_by_iso_code(code)
        assert found is not None and found.id == country.id
    assert country.id in [c.id for c in await repository.list_all()]


async def test_category_children_and_slug(session: AsyncSession) -> None:
    parent = await make_category(session, slug="fixture-hazard")
    child = await make_category(session, slug="fixture-quake", parent_id=parent.id)
    repository = CategoryRepository(session)
    assert [c.id for c in await repository.list_children(parent.id)] == [child.id]
    found = await repository.get_by_slug("fixture-quake")
    assert found is not None and found.parent_id == parent.id


async def test_events_by_time_and_by_source_record(session: AsyncSession) -> None:
    source = await make_source(session)
    record = await make_record(session, source)
    category = await make_category(session)
    event = await make_event(session, category=category, record=record)
    repository = EventRepository(session)
    assert [e.id for e in await repository.find_by_source_record(record.id)] == [event.id]
    listed = await repository.list_by_time(EventFilter(category_id=category.id))
    assert [e.id for e in listed] == [event.id]
    with pytest.raises(ValueError, match="limit"):
        await repository.list_by_time(EventFilter(limit=0))


async def test_entity_by_wikidata_id(session: AsyncSession) -> None:
    repository = EntityRepository(session)
    entity = await repository.add(
        Entity(entity_type=EntityType.ORGANIZATION, name="Fixture", wikidata_id="Q99999999")
    )
    found = await repository.get_by_wikidata_id("Q99999999")
    assert found is not None and found.id == entity.id


async def test_new_summary_replaces_current_one(session: AsyncSession) -> None:
    event = await make_event(session)
    repository = EventSummaryRepository(session)

    def summary(text: str) -> EventSummary:
        return EventSummary(
            event_id=event.id,
            language="en",
            summary_text=text,
            producer=Producer.AI,
            model_name="fixture-model",
            prompt_version="v1",
            generated_at=FIXTURE_TIME,
        )

    first = await repository.add_current(summary("Fixture first."))
    second = await repository.add_current(summary("Fixture second."))
    current = await repository.current_for_event(event.id, "en")
    assert current is not None and current.id == second.id
    await session.refresh(first)
    assert first.is_current is False
    assert await repository.current_for_event(event.id, "fr") is None


async def test_claims_listed_with_evidence(session: AsyncSession) -> None:
    source = await make_source(session)
    record = await make_record(session, source)
    event = await make_event(session)
    repository = ClaimRepository(session)
    claim = await repository.add(
        Claim(event_id=event.id, statement="Fixture claim.", producer=Producer.HUMAN)
    )
    await repository.add_evidence(
        ClaimEvidence(
            claim_id=claim.id,
            source_record_id=record.id,
            stance=EvidenceStance.REFUTES,
            excerpt="fixture",
        )
    )
    session.expunge_all()
    [loaded] = await repository.list_for_event(event.id)
    assert [(e.source_record_id, e.stance) for e in loaded.evidence] == [
        (record.id, EvidenceStance.REFUTES)
    ]
