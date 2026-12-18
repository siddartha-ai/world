"""Enrichment and deduplication against real PostGIS, on SYNTHETIC reports.

Each scenario stores canonical events the way the ingestion pipeline does
(source record first, then the event) and runs ``process_event``.
"""

import uuid
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.fixtures.synthetic_reports import FIXTURE_NOW, OCCURRED, offset_lat, report
from tests.integration.db.factories import make_record, make_source
from worldnexus.modules.events.models import DecisionOutcome, ProcessingStepKind
from worldnexus.modules.events.processing import process_event, process_pending
from worldnexus.modules.events.schemas import CanonicalEvent
from worldnexus.modules.events.service import record_canonical_event, update_canonical_event

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


class Reports:
    """Stores synthetic reports with their source records, one source per slug."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.sources: dict[str, Any] = {}  # Any: Source rows from the factory

    async def store(self, event: CanonicalEvent) -> uuid.UUID:
        ref = event.source_records[0]
        if ref.source_slug not in self.sources:
            self.sources[ref.source_slug] = await make_source(self.session, slug=ref.source_slug)
        await make_record(self.session, self.sources[ref.source_slug], external_id=ref.external_id)
        stored = await record_canonical_event(self.session, event)
        return stored.id

    async def add(self, event: CanonicalEvent) -> uuid.UUID:
        event_id = await self.store(event)
        await process_event(self.session, event_id, now=FIXTURE_NOW)
        return event_id

    async def rows(self, sql: str, **params: object) -> list[Any]:
        return list((await self.session.execute(text(sql), params)).all())

    async def cluster_of(self, event_id: uuid.UUID) -> uuid.UUID:
        [(cluster_id,)] = await self.rows(
            "SELECT cluster_id FROM events_event_cluster_member WHERE event_id = :id", id=event_id
        )
        return uuid.UUID(str(cluster_id))


@pytest.fixture
def reports(session: AsyncSession) -> Reports:
    return Reports(session)


def quake(external_id: str, **overrides: Any) -> CanonicalEvent:  # Any: report() kwargs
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


async def test_duplicate_reports_are_grouped_and_both_kept(reports: Reports) -> None:
    first = await reports.add(report("fixture-dup-a"))
    second = await reports.add(report("fixture-dup-b", source="fixture-wire"))

    assert await reports.cluster_of(first) == await reports.cluster_of(second)
    [cluster] = await reports.rows(
        "SELECT report_count, representative_event_id FROM events_event_cluster WHERE id = :id",
        id=await reports.cluster_of(first),
    )
    assert cluster == (2, first)
    [decision] = await reports.rows(
        "SELECT outcome, rule, grouped, rationale, signals FROM events_dedup_decision"
        " WHERE event_id = :id",
        id=second,
    )
    assert decision[0:3] == ("duplicate", "same_title_time_place", True)
    assert "same normalized title" in decision[3]
    assert decision[4]["distance_km"] == 0
    # Each report keeps its own event and source record: nothing was merged.
    links = await reports.rows(
        "SELECT s.event_id, r.external_id FROM events_event_source s"
        " JOIN sources_source_record r ON r.id = s.source_record_id"
        " WHERE s.event_id IN (:a, :b) ORDER BY r.external_id",
        a=first,
        b=second,
    )
    assert links == [(first, "fixture-dup-a"), (second, "fixture-dup-b")]


async def test_near_duplicate_earthquake_reports_are_grouped(reports: Reports) -> None:
    first = await reports.add(quake("fx-near-1"))
    second = await reports.add(
        quake(
            "fx-near-2",
            title="FIXTURE: M 4.6 - 9 km SSW of Fixtureville",
            occurred_at=OCCURRED + timedelta(seconds=30),
            lat=offset_lat(5),
            source="fixture-seismic-b",
        )
    )

    assert await reports.cluster_of(first) == await reports.cluster_of(second)
    [(outcome, member_decision)] = await reports.rows(
        "SELECT d.outcome, m.decision_id = d.id FROM events_dedup_decision d"
        " JOIN events_event_cluster_member m ON m.event_id = d.event_id"
        " WHERE d.event_id = :id",
        id=second,
    )
    assert outcome == DecisionOutcome.NEAR_DUPLICATE.value
    assert member_decision  # the membership points at the decision that explains it


async def test_a_third_matching_report_joins_the_existing_group(reports: Reports) -> None:
    first = await reports.add(report("fixture-g-1"))
    await reports.add(report("fixture-g-2", source="fixture-wire"))
    third = await reports.add(report("fixture-g-3", source="fixture-agency"))

    assert await reports.rows(
        "SELECT report_count FROM events_event_cluster WHERE id = :id",
        id=await reports.cluster_of(third),
    ) == [(3,)]
    assert await reports.cluster_of(first) == await reports.cluster_of(third)


async def test_unrelated_reports_are_not_grouped_and_say_why(reports: Reports) -> None:
    near = await reports.add(report("fixture-u-1"))
    far = await reports.add(
        report("fixture-u-2", lat=offset_lat(400), place_name="Fixturetown, Fixture Region")
    )
    other_kind = await reports.add(
        report(
            "fixture-u-3", title="FIXTURE: Fighting in Fixtureville", subcategory="armed-conflict"
        )
    )

    clusters = {await reports.cluster_of(e) for e in (near, far, other_kind)}
    assert len(clusters) == 3
    decisions = await reports.rows(
        "SELECT event_id, outcome, rule, grouped FROM events_dedup_decision"
        " WHERE event_id IN (:far, :other) ORDER BY event_id",
        far=far,
        other=other_kind,
    )
    # 400 km is beyond any matching radius, so the far report is not even a candidate.
    assert not [d for d in decisions if d[0] == far and d[3]]
    assert (other_kind, "distinct", "blocked_subcategory", False) in decisions


async def test_reports_without_points_are_flagged_not_grouped(reports: Reports) -> None:
    a = await reports.add(report("fixture-np-1", title="FIXTURE: Protest", location=None))
    b = await reports.add(report("fixture-np-2", title="FIXTURE: Protest", location=None))

    assert await reports.cluster_of(a) != await reports.cluster_of(b)
    [(outcome, grouped, rationale)] = await reports.rows(
        "SELECT outcome, grouped, rationale FROM events_dedup_decision WHERE event_id = :id",
        id=b,
    )
    assert (outcome, grouped) == ("possible_duplicate", False)
    assert "no usable points" in rationale


async def test_an_update_that_no_longer_matches_leaves_the_group(
    reports: Reports, session: AsyncSession
) -> None:
    first = await reports.add(report("fixture-up-1"))
    second = await reports.add(report("fixture-up-2", source="fixture-wire"))
    assert await reports.cluster_of(first) == await reports.cluster_of(second)

    moved = report(
        "fixture-up-2", source="fixture-wire", lat=offset_lat(300), place_name="Fixturetown"
    )
    await update_canonical_event(session, second, moved)
    result = await process_event(session, second, now=FIXTURE_NOW)

    assert result.cluster_step is ProcessingStepKind.CLUSTER_LEFT
    assert await reports.cluster_of(first) != await reports.cluster_of(second)
    assert await reports.rows(
        "SELECT report_count FROM events_event_cluster WHERE id = :id",
        id=await reports.cluster_of(first),
    ) == [(1,)]
    steps = await reports.rows(
        "SELECT step FROM events_processing_step WHERE event_id = :id ORDER BY created_at, id",
        id=second,
    )
    assert [s[0] for s in steps][-1] == "cluster_left"
    # Decisions are history: the original duplicate decision is still there.
    outcomes = await reports.rows(
        "SELECT outcome FROM events_dedup_decision WHERE event_id = :id ORDER BY created_at, id",
        id=second,
    )
    assert [o[0] for o in outcomes] == ["duplicate", "distinct"]


async def test_reprocessing_an_unchanged_event_keeps_its_group(
    reports: Reports, session: AsyncSession
) -> None:
    first = await reports.add(report("fixture-k-1"))
    second = await reports.add(report("fixture-k-2", source="fixture-wire"))
    cluster = await reports.cluster_of(second)

    result = await process_event(session, second, now=FIXTURE_NOW)

    assert result.cluster_step is ProcessingStepKind.CLUSTER_KEPT
    assert result.grouped_with == first
    assert await reports.cluster_of(second) == cluster


async def test_pending_events_are_processed(reports: Reports, session: AsyncSession) -> None:
    stored = [
        await reports.store(report("fixture-p-1")),
        await reports.store(report("fixture-p-2", source="fixture-wire")),
    ]

    results = await process_pending(session, now=FIXTURE_NOW)

    assert {r.event_id for r in results} >= set(stored)
    assert await reports.cluster_of(stored[0]) == await reports.cluster_of(stored[1])
    assert await process_pending(session, now=FIXTURE_NOW) == []
