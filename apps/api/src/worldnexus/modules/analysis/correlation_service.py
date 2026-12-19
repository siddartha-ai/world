"""Event correlation: finding candidates, storing results, re-evaluation and the graph
read (ADR-0028). The rules themselves are pure, in ``correlation.py``.

Candidates for an event come from the events module's digests: events of the
other side's categories in the rule's time window (in the same countries, or
near its point, when the rule needs geography), events naming the same
organizations, and every event it is already correlated with, so a stored
correlation that no longer qualifies is switched off rather than left
standing. Candidate queries are bounded (``MAX_RELATED`` per query in the
events module), so on a busy day the newest events win; the bound is noted
in docs/architecture/event-correlation.md.
"""

import uuid
from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.modules.analysis.correlation import (
    CORRELATION_VERSION,
    WIDE_HAZARD_RADIUS_KM,
    Correlation,
    Entity,
    Subject,
    correlate,
    hazard_radius_km,
    rules_touching,
)
from worldnexus.modules.analysis.models import CorrelationLabel, EventCorrelation
from worldnexus.modules.analysis.repository import CorrelationRepository
from worldnexus.modules.analysis.schemas import (
    CorrelationEdgeOut,
    CorrelationEvidenceOut,
    CorrelationNodeOut,
    EventCorrelationGraph,
)
from worldnexus.modules.events import (
    EventDigest,
    event_digests,
    events_in_categories,
    events_sharing_actors,
    nearby_events,
)

MAX_CORRELATIONS_PER_EVENT: Final = 25
MAX_GRAPH_NODES: Final = 40
_LABEL_RANK: Final = {label: rank for rank, label in enumerate(CorrelationLabel)}


async def _candidates(session: AsyncSession, digest: EventDigest) -> dict[uuid.UUID, EventDigest]:
    found: dict[uuid.UUID, EventDigest] = {}
    for rule, role in rules_touching(digest):
        other_side = rule.exposed if role == "driver" else rule.drivers
        if role == "driver":
            start = digest.occurred_at - rule.before
            end = (digest.occurred_until or digest.occurred_at) + rule.after
        else:
            start, end = digest.occurred_at - rule.after, digest.occurred_at + rule.before
        countries = sorted(set(digest.country_codes)) if rule.geography == "proximity" else None
        batches: list[list[EventDigest]] = []
        if countries is None or countries:
            batches.append(
                await events_in_categories(
                    session,
                    digest,
                    categories=list(other_side),
                    start=start,
                    end=end,
                    countries=countries,
                )
            )
        if rule.geography == "proximity":
            radius = hazard_radius_km(digest) if role == "driver" else WIDE_HAZARD_RADIUS_KM
            batches.append(
                await nearby_events(
                    session, digest, radius_km=radius, window=max(rule.before, rule.after)
                )
            )
        else:
            actors = list(digest.organizations)
            if actors:
                batches.append(
                    await events_sharing_actors(
                        session, digest, actors, window=max(rule.before, rule.after)
                    )
                )
        for batch in batches:
            for other in batch:
                if other.category in other_side:
                    found.setdefault(other.id, other)
    return found


async def _subjects(
    session: AsyncSession, digests: Iterable[EventDigest]
) -> dict[uuid.UUID, Subject]:
    digests = list(digests)
    material = await CorrelationRepository(session).material(
        [r for d in digests for r in d.source_record_ids]
    )
    subjects: dict[uuid.UUID, Subject] = {}
    for digest in digests:
        texts = tuple(
            (record_id, material[record_id].text)
            for record_id in digest.source_record_ids
            if record_id in material
        )
        entities = frozenset(
            Entity(entity_type, name)
            for record_id in digest.source_record_ids
            if record_id in material
            for entity_type, name in material[record_id].entities
        )
        subjects[digest.id] = Subject(digest=digest, texts=texts, entities=entities)
    return subjects


def _row(correlation: Correlation, job_id: uuid.UUID | None) -> dict[str, object]:
    return {
        "from_event_id": correlation.from_event_id,
        "to_event_id": correlation.to_event_id,
        "relation_type": correlation.relation_type,
        "label": correlation.label,
        "confidence": correlation.confidence,
        "explanation": correlation.explanation,
        "evidence": correlation.evidence,
        "supporting_record_ids": list(correlation.supporting_record_ids),
        "rule_version": CORRELATION_VERSION,
        "evaluated_at": correlation.evaluated_at,
        "expires_at": correlation.expires_at,
        "job_id": job_id,
    }


def _strongest(correlations: Sequence[Correlation], limit: int) -> list[Correlation]:
    ordered = sorted(
        correlations,
        key=lambda c: (_LABEL_RANK[c.label], -c.confidence, str(c.to_event_id)),
    )
    return ordered[:limit]


async def correlate_events(
    session: AsyncSession,
    events: Sequence[EventDigest],
    *,
    now: datetime,
    job_id: uuid.UUID | None = None,
) -> list[Correlation]:
    """Find, store and re-check the correlations of ``events``: new ones are stored,
    stored ones are refreshed, and stored ones that no longer qualify (or whose event
    was retracted) are switched off with the reason."""
    repo = CorrelationRepository(session)
    await repo.lock_events([e.id for e in events])
    existing = await repo.for_events([e.id for e in events], active_only=True)
    found: list[Correlation] = []
    retracted = {e.id for e in events if e.status == "retracted"}
    for event in events:
        if event.id in retracted:
            continue
        candidates = await _candidates(session, event)
        known = {
            c.to_event_id if c.from_event_id == event.id else c.from_event_id
            for c in existing
            if event.id in (c.from_event_id, c.to_event_id)
        }
        missing = [i for i in known if i not in candidates]
        candidates.update(await event_digests(session, missing))
        subjects = await _subjects(session, [event, *candidates.values()])
        mine: list[Correlation] = []
        for other_id in sorted(candidates):
            mine.extend(correlate(subjects[event.id], subjects[other_id], now=now))
        found.extend(_strongest(mine, MAX_CORRELATIONS_PER_EVENT))
    unique: dict[tuple[uuid.UUID, uuid.UUID, str], Correlation] = {}
    for correlation in found:
        key = (correlation.from_event_id, correlation.to_event_id, correlation.relation_type)
        unique.setdefault(key, correlation)
    await repo.upsert([_row(c, job_id) for c in unique.values()])
    stale_retracted = [
        c.id for c in existing if c.from_event_id in retracted or c.to_event_id in retracted
    ]
    await repo.deactivate(stale_retracted, reason="an event was retracted", now=now)
    stale = [
        c.id
        for c in existing
        if c.id not in stale_retracted
        and (c.from_event_id, c.to_event_id, c.relation_type) not in unique
    ]
    await repo.deactivate(
        stale,
        reason=f"re-evaluated with rules {CORRELATION_VERSION}: no longer supported",
        now=now,
    )
    return list(unique.values())


async def reevaluate_expired(session: AsyncSession, *, now: datetime, limit: int = 200) -> int:
    """Re-evaluate active correlations past their expiry: each is refreshed, relabelled
    or switched off. Returns how many expired correlations were looked at."""
    due = await CorrelationRepository(session).due(now, limit=limit)
    if not due:
        return 0
    repo = CorrelationRepository(session)
    ids = {i for c in due for i in (c.from_event_id, c.to_event_id)}
    await repo.lock_events(list(ids))
    digests = await event_digests(session, list(ids))
    subjects = await _subjects(session, digests.values())
    rows: list[dict[str, object]] = []
    gone: list[uuid.UUID] = []
    lapsed: list[uuid.UUID] = []
    for stored in due:
        first, second = subjects.get(stored.from_event_id), subjects.get(stored.to_event_id)
        if first is None or second is None:
            gone.append(stored.id)
            continue
        match = next(
            (
                c
                for c in correlate(first, second, now=now)
                if c.from_event_id == stored.from_event_id
                and c.relation_type == stored.relation_type
            ),
            None,
        )
        if match is None:
            lapsed.append(stored.id)
        else:
            rows.append(_row(match, stored.job_id))
    await repo.upsert(rows)
    await repo.deactivate(gone, reason="an event no longer exists", now=now)
    await repo.deactivate(
        lapsed,
        reason=f"re-evaluated with rules {CORRELATION_VERSION}: no longer supported",
        now=now,
    )
    return len(due)


# --- the graph read -------------------------------------------------------------------


def _evidence(raw: dict[str, object]) -> CorrelationEvidenceOut:
    def strings(key: str) -> list[str]:
        value = raw.get(key)
        return [str(v) for v in value] if isinstance(value, list) else []

    def number(key: str) -> float | None:
        value = raw.get(key)
        return float(value) if isinstance(value, int | float) else None

    def text(key: str) -> str | None:
        value = raw.get(key)
        return value if isinstance(value, str) and value else None

    record = text("attribution_record_id")
    try:
        record_id = uuid.UUID(record) if record else None
    except ValueError:
        record_id = None
    return CorrelationEvidenceOut(
        lag_hours=number("lag_hours"),
        distance_km=number("distance_km"),
        proximity=text("proximity"),
        shared_countries=strings("shared_countries"),
        shared_entities=strings("shared_entities"),
        shared_locations=strings("shared_locations"),
        shared_industries=strings("shared_industries"),
        shared_terms=strings("shared_terms"),
        hazard_mentioned=strings("hazard_mentioned"),
        attribution_excerpt=text("attribution_excerpt"),
        attribution_record_id=record_id,
    )


def _edge(row: EventCorrelation, now: datetime) -> CorrelationEdgeOut:
    return CorrelationEdgeOut(
        id=row.id,
        from_event_id=row.from_event_id,
        to_event_id=row.to_event_id,
        relation_type=row.relation_type.value,
        label=row.label.value,
        confidence=float(row.confidence),
        explanation=row.explanation,
        evidence=_evidence(row.evidence),
        supporting_record_ids=list(row.supporting_record_ids),
        rule_version=row.rule_version,
        evaluated_at=row.evaluated_at,
        expires_at=row.expires_at,
        is_active=row.is_active,
        expired=row.expires_at <= now,
        inactive_reason=row.inactive_reason,
    )


def _node(digest: EventDigest, depth: int) -> CorrelationNodeOut:
    return CorrelationNodeOut(
        event_id=digest.id,
        title=digest.title,
        category=digest.category,
        subcategory=digest.subcategory,
        severity_level=digest.severity_level,
        status=digest.status,
        occurred_at=digest.occurred_at,
        place_name=digest.place_name,
        country_codes=list(digest.country_codes),
        depth=depth,
    )


async def correlation_graph(
    session: AsyncSession,
    event_id: uuid.UUID,
    *,
    now: datetime,
    depth: int = 1,
    include_stale: bool = False,
) -> EventCorrelationGraph | None:
    """The event and its correlations out to ``depth`` hops (1 or 2), at most
    ``MAX_GRAPH_NODES`` events. Expired or switched-off correlations only with
    ``include_stale``. None if the event does not exist."""
    center = await event_digests(session, [event_id])
    if event_id not in center:
        return None
    repo = CorrelationRepository(session)
    depths: dict[uuid.UUID, int] = {event_id: 0}
    edges: dict[uuid.UUID, EventCorrelation] = {}
    frontier = [event_id]
    truncated = False
    for hop in range(1, max(1, min(depth, 2)) + 1):
        rows = await repo.for_events(frontier, active_only=not include_stale)
        next_frontier: list[uuid.UUID] = []
        for row in rows:
            if not include_stale and row.expires_at <= now:
                continue
            for end in (row.from_event_id, row.to_event_id):
                if end not in depths:
                    if len(depths) >= MAX_GRAPH_NODES:
                        truncated = True
                        break
                    depths[end] = hop
                    next_frontier.append(end)
            if row.from_event_id in depths and row.to_event_id in depths:
                edges.setdefault(row.id, row)
        frontier = next_frontier
        if not frontier:
            break
    digests = await event_digests(session, list(depths))
    nodes = [
        _node(digests[i], d)
        for i, d in sorted(depths.items(), key=lambda kv: (kv[1], str(kv[0])))
        if i in digests
    ]
    present = {n.event_id for n in nodes}
    edge_rows = sorted(
        (e for e in edges.values() if e.from_event_id in present and e.to_event_id in present),
        key=lambda e: (_LABEL_RANK[e.label], -e.confidence, str(e.id)),
    )
    evaluated = [e.evaluated_at for e in edge_rows]
    return EventCorrelationGraph(
        event_id=event_id,
        nodes=nodes,
        edges=[_edge(e, now) for e in edge_rows],
        truncated=truncated,
        evaluated_at=max(evaluated) if evaluated else None,
    )


__all__ = [
    "MAX_CORRELATIONS_PER_EVENT",
    "MAX_GRAPH_NODES",
    "correlate_events",
    "correlation_graph",
    "reevaluate_expired",
]
