"""The enrichment pipeline: enrich an event, deduplicate it, group it, record what happened.

``process_event`` runs after an event is created or updated (the ingestion
pipeline calls it for every changed record; ``python -m worldnexus.ingest
enrich`` runs it for events that predate it):

1. ``enrich`` the event and store the result in ``events_event_enrichment``;
2. fetch candidates: enriched, non-retracted events of the same category in
   the time window that are near it, share its normalized title or a provider
   identifier (or, with no usable point, share a country);
3. ``compare`` it with each candidate and store every decision, with its
   signals and rationale, in ``events_dedup_decision``;
4. put it in the cluster of its best grouping match (duplicate or near
   duplicate), keep it where it is if it still matches its cluster, or give
   it a cluster of its own;
5. append each step to ``events_processing_step``.

Source records and events are never merged or deleted: grouping only links
reports. The caller owns the transaction (ADR-0021, docs/architecture/enrichment.md).
"""

import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.core.settings import Settings
from worldnexus.db.engine import create_async_db_engine
from worldnexus.db.session import create_async_session_factory
from worldnexus.modules.events.dedup import (
    DEDUP_VERSION,
    MAX_RADIUS_KM,
    Decision,
    MatchProfile,
    compare,
    match_rule,
)
from worldnexus.modules.events.enrichment import ENRICHMENT_VERSION, Enrichment, actor_keys, enrich
from worldnexus.modules.events.models import (
    DecisionOutcome,
    DedupDecision,
    Event,
    EventStatus,
    ProcessingStep,
    ProcessingStepKind,
)
from worldnexus.modules.events.repository import (
    CandidateQuery,
    CandidateRow,
    ClusterRepository,
    DedupDecisionRepository,
    EnrichmentRepository,
    EventRepository,
    ProcessingStepRepository,
    events_without_enrichment,
    mark_seen,
)
from worldnexus.modules.events.service import load_canonical_event

PIPELINE_VERSION: Final = f"e{ENRICHMENT_VERSION}.d{DEDUP_VERSION}"
MAX_CANDIDATES: Final = 25
_MAX_SUMMARY: Final = 1_000
_BATCH: Final = 200


@dataclass(frozen=True, slots=True)
class ProcessingResult:
    """What ``process_event`` did to one event."""

    event_id: uuid.UUID
    cluster_id: uuid.UUID
    cluster_step: ProcessingStepKind
    decisions: dict[str, int]  # outcome -> count
    grouped_with: uuid.UUID | None  # the candidate whose cluster it joined or kept

    @property
    def grouped(self) -> bool:
        return self.grouped_with is not None


async def record_step(
    session: AsyncSession,
    event_id: uuid.UUID,
    step: ProcessingStepKind,
    summary: str,
    *,
    details: dict[str, Any] | None = None,  # Any: JSON-serializable step facts
    run_id: uuid.UUID | None = None,
) -> None:
    """Append one entry to the event's processing history."""
    await ProcessingStepRepository(session).add(
        ProcessingStep(
            event_id=event_id,
            step=step,
            pipeline_version=PIPELINE_VERSION,
            summary=summary[:_MAX_SUMMARY],
            details=details or {},
            ingestion_run_id=run_id,
        )
    )


async def record_seen(session: AsyncSession, event_id: uuid.UUID, seen_at: datetime) -> None:
    """A record of the event was received (changed or not): move last-seen timestamps on."""
    await mark_seen(session, event_id, seen_at)
    await ClusterRepository(session).touch_last_seen(event_id, seen_at)


async def process_event(
    session: AsyncSession,
    event_id: uuid.UUID,
    *,
    now: datetime,
    run_id: uuid.UUID | None = None,
) -> ProcessingResult:
    """Enrich, deduplicate and group one event. Raises ``LookupError`` if it does not exist."""
    events = EventRepository(session)
    event = await events.get(event_id)
    canonical = await load_canonical_event(session, event_id)
    if event is None or canonical is None:
        msg = f"event {event_id} does not exist"
        raise LookupError(msg)
    await session.refresh(event)  # last_seen_at may have been raised by SQL

    enrichment = enrich(canonical)
    await EnrichmentRepository(session).upsert(event_id, _enrichment_values(enrichment, now))
    await record_step(
        session,
        event_id,
        ProcessingStepKind.ENRICHED,
        _enrichment_summary(enrichment),
        details={"fingerprint": enrichment.fingerprint, **enrichment.details()},
        run_id=run_id,
    )
    if event.status is EventStatus.RETRACTED:
        return await detach(session, event, run_id=run_id, reason="the event is retracted")

    profile = MatchProfile.from_enrichment(enrichment)
    candidates = await _candidates(session, event, enrichment, profile)
    compared = [(row, compare(profile, _candidate_profile(row))) for row in candidates]
    best = _best(compared)
    clusters = ClusterRepository(session)
    current = await clusters.membership(event_id)
    memberships = await clusters.memberships([row.event_id for row, _ in compared])

    # Which decision explains where the event ends up.
    keeper: tuple[CandidateRow, Decision] | None = None
    if current is not None:
        keeper = next(
            (
                (row, decision)
                for row, decision in sorted(compared, key=_strength)
                if decision.outcome.groups and memberships.get(row.event_id) == current.cluster_id
            ),
            None,
        )
    linking = keeper or best
    stored = await _store_decisions(session, event_id, compared, linking, run_id)
    counts = Counter(decision.outcome.value for _, decision in compared)
    await record_step(
        session,
        event_id,
        ProcessingStepKind.DEDUPLICATED,
        _dedup_summary(len(compared), counts),
        details={"candidates": len(compared), "outcomes": dict(counts)},
        run_id=run_id,
    )

    if keeper is not None and current is not None:
        await clusters.refresh(current.cluster_id)
        await record_step(
            session,
            event_id,
            ProcessingStepKind.CLUSTER_KEPT,
            f"still matches its group ({keeper[1].outcome.value} of event {keeper[0].event_id})",
            details={
                "cluster_id": str(current.cluster_id),
                "decision_id": str(stored[keeper[0].event_id]),
            },
            run_id=run_id,
        )
        return ProcessingResult(
            event_id,
            current.cluster_id,
            ProcessingStepKind.CLUSTER_KEPT,
            dict(counts),
            keeper[0].event_id,
        )

    if best is not None:
        row, decision = best
        target = memberships.get(row.event_id)
        if target is None:  # an enriched event always has a cluster; heal if not
            candidate = await events.get(row.event_id)
            if candidate is None:  # pragma: no cover - deleted concurrently
                msg = f"candidate event {row.event_id} disappeared"
                raise LookupError(msg)
            target = (await clusters.create_for(candidate)).id
        left = await clusters.move(event_id, target, stored[row.event_id])
        await clusters.refresh(target)
        if left is not None and left != target:
            await clusters.refresh(left)
        await record_step(
            session,
            event_id,
            ProcessingStepKind.CLUSTER_JOINED,
            f"grouped with event {row.event_id}: {decision.rationale}",
            details={
                "cluster_id": str(target),
                "left_cluster_id": str(left) if left else None,
                "decision_id": str(stored[row.event_id]),
                "outcome": decision.outcome.value,
            },
            run_id=run_id,
        )
        return ProcessingResult(
            event_id, target, ProcessingStepKind.CLUSTER_JOINED, dict(counts), row.event_id
        )

    if current is None:
        cluster = await clusters.create_for(event)
        await record_step(
            session,
            event_id,
            ProcessingStepKind.CLUSTER_CREATED,
            "no matching report: first report of a new group",
            details={"cluster_id": str(cluster.id)},
            run_id=run_id,
        )
        return ProcessingResult(
            event_id, cluster.id, ProcessingStepKind.CLUSTER_CREATED, dict(counts), None
        )
    return await detach(
        session,
        event,
        run_id=run_id,
        reason="it no longer matches any report in its group",
        counts=dict(counts),
    )


async def detach(
    session: AsyncSession,
    event: Event,
    *,
    run_id: uuid.UUID | None,
    reason: str,
    counts: dict[str, int] | None = None,
) -> ProcessingResult:
    """Give ``event`` a cluster of its own (if it shares one), recording why."""
    clusters = ClusterRepository(session)
    current = await clusters.membership(event.id)
    if current is None:
        cluster = await clusters.create_for(event)
        await record_step(
            session,
            event.id,
            ProcessingStepKind.CLUSTER_CREATED,
            f"in a group of its own: {reason}",
            details={"cluster_id": str(cluster.id)},
            run_id=run_id,
        )
        return ProcessingResult(
            event.id, cluster.id, ProcessingStepKind.CLUSTER_CREATED, counts or {}, None
        )
    others = [
        member for member in await clusters.member_ids(current.cluster_id) if member != event.id
    ]
    if not others:
        await clusters.refresh(current.cluster_id)
        return ProcessingResult(
            event.id, current.cluster_id, ProcessingStepKind.CLUSTER_KEPT, counts or {}, None
        )
    left = current.cluster_id  # read before the move rewrites the membership row
    cluster = await clusters.create_for(event)
    await clusters.refresh(left)
    await record_step(
        session,
        event.id,
        ProcessingStepKind.CLUSTER_LEFT,
        f"left its group: {reason}",
        details={"cluster_id": str(cluster.id), "left_cluster_id": str(left)},
        run_id=run_id,
    )
    return ProcessingResult(
        event.id, cluster.id, ProcessingStepKind.CLUSTER_LEFT, counts or {}, None
    )


async def process_pending(
    session: AsyncSession, *, now: datetime, limit: int = 500, reprocess_stale: bool = False
) -> list[ProcessingResult]:
    """Process events that were never enriched (or, optionally, by an older version)."""
    ids = await events_without_enrichment(
        session,
        limit=limit,
        include_stale_version=ENRICHMENT_VERSION if reprocess_stale else None,
    )
    results: list[ProcessingResult] = []
    for event_id in ids:
        async with session.begin_nested():
            results.append(await process_event(session, event_id, now=now))
    return results


async def run_enrichment(
    *, settings: Settings, limit: int = 10_000, reprocess_stale: bool = False
) -> dict[str, int]:
    """Process pending events in committed batches (``python -m worldnexus.ingest enrich``)."""
    engine = create_async_db_engine(settings)
    sessions = create_async_session_factory(engine)
    totals: Counter[str] = Counter()
    try:
        while totals["processed"] < limit:
            async with sessions() as session:
                results = await process_pending(
                    session,
                    now=datetime.now(UTC),
                    limit=min(_BATCH, limit - totals["processed"]),
                    reprocess_stale=reprocess_stale,
                )
                await session.commit()
            if not results:
                break
            totals["processed"] += len(results)
            totals["grouped"] += sum(result.grouped for result in results)
    finally:
        await engine.dispose()
    return dict(totals)


# --- helpers ------------------------------------------------------------------------


def _enrichment_values(enrichment: Enrichment, now: datetime) -> dict[str, object]:
    primary = enrichment.primary_country
    return {
        "version": enrichment.version,
        "normalized_title": enrichment.normalized_title[:1000],
        "title_tokens": list(enrichment.title_tokens),
        "title_key": enrichment.title_key,
        "fingerprint": enrichment.fingerprint,
        "country_codes": list(enrichment.country_codes),
        "primary_country_code": primary.alpha2 if primary else None,
        "primary_country_method": primary.method if primary else None,
        "location_status": enrichment.location.status,
        "usable_for_proximity": enrichment.location.usable_for_proximity,
        "day_precision": enrichment.day_precision,
        "subcategory": enrichment.category.subcategory,
        "subcategory_method": enrichment.category.subcategory_method,
        "organizations": list(enrichment.organizations),
        "persons": list(enrichment.persons),
        "named_locations": list(enrichment.named_locations),
        "identifiers": list(enrichment.identifiers),
        "details": enrichment.details(),
        "enriched_at": now,
    }


async def _candidates(
    session: AsyncSession, event: Event, enrichment: Enrichment, profile: MatchProfile
) -> list[CandidateRow]:
    rule = match_rule(profile.category, profile.subcategory)
    window = max(rule.time_tolerance, timedelta(days=rule.day_tolerance + 1))
    point = profile.usable_for_proximity and profile.lat is not None and profile.lon is not None
    return await EnrichmentRepository(session).find_candidates(
        CandidateQuery(
            event_id=event.id,
            category_id=event.category_id,
            start=event.occurred_at - window,
            end=event.occurred_at + window,
            title_key=enrichment.title_key,
            identifiers=enrichment.identifiers,
            country_codes=enrichment.country_codes,
            lat=profile.lat if point else None,
            lon=profile.lon if point else None,
            radius_m=MAX_RADIUS_KM * 1000 if point else None,
            limit=MAX_CANDIDATES,
        )
    )


def _candidate_profile(row: CandidateRow) -> MatchProfile:
    en = row.enrichment
    return MatchProfile(
        category=row.category,
        subcategory=en.subcategory,
        normalized_title=en.normalized_title,
        title_tokens=frozenset(en.title_tokens),
        occurred_at=row.occurred_at,
        day_precision=en.day_precision,
        lat=row.lat,
        lon=row.lon,
        precision=row.precision,
        usable_for_proximity=en.usable_for_proximity and row.lat is not None,
        actor_keys=actor_keys(en.organizations, en.persons),
        identifiers=frozenset(en.identifiers),
        country_codes=frozenset(en.country_codes),
    )


def _strength(item: tuple[CandidateRow, Decision]) -> tuple[int, float, str]:
    row, decision = item
    return (decision.outcome.rank, -float(decision.score), str(row.event_id))


def _best(compared: list[tuple[CandidateRow, Decision]]) -> tuple[CandidateRow, Decision] | None:
    grouping = [item for item in compared if item[1].outcome.groups]
    return min(grouping, key=_strength) if grouping else None


async def _store_decisions(
    session: AsyncSession,
    event_id: uuid.UUID,
    compared: list[tuple[CandidateRow, Decision]],
    linking: tuple[CandidateRow, Decision] | None,
    run_id: uuid.UUID | None,
) -> dict[uuid.UUID, uuid.UUID]:
    """Store every decision; returns candidate event id -> decision id."""
    rows = [
        DedupDecision(
            event_id=event_id,
            candidate_event_id=row.event_id,
            outcome=decision.outcome,
            rule=decision.rule,
            score=decision.score,
            signals=decision.signals.as_dict(),
            rationale=decision.rationale[:2000],
            grouped=linking is not None and linking[0].event_id == row.event_id,
            engine_version=DEDUP_VERSION,
            ingestion_run_id=run_id,
        )
        for row, decision in compared
    ]
    await DedupDecisionRepository(session).add_all(rows)
    return {row.candidate_event_id: row.id for row in rows}


def _enrichment_summary(enrichment: Enrichment) -> str:
    countries = ", ".join(enrichment.country_codes) or "none"
    primary = enrichment.primary_country
    category = enrichment.category
    parts = [
        f"countries {countries}"
        + (f" (event in {primary.alpha2}, from {primary.method.value})" if primary else ""),
        f"location {enrichment.location.status.value}",
        f"subcategory {category.subcategory or 'none'}"
        + (f" ({category.subcategory_method.value})" if category.subcategory_method else ""),
        f"{len(enrichment.organizations)} organization(s)",
        f"{len(enrichment.named_locations)} named location(s)",
    ]
    return "; ".join(parts)


def _dedup_summary(total: int, counts: Counter[str]) -> str:
    if total == 0:
        return "no candidate reports in its time window"
    order = [outcome.value for outcome in DecisionOutcome]
    details = ", ".join(f"{counts[o]} {o.replace('_', ' ')}" for o in order if counts[o])
    return f"compared with {total} candidate report(s): {details}"


__all__ = [
    "PIPELINE_VERSION",
    "ProcessingResult",
    "detach",
    "process_event",
    "process_pending",
    "record_seen",
    "record_step",
    "run_enrichment",
]
