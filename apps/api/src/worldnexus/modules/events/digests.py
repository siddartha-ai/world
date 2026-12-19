"""Read-only digests of stored events for other modules (the analysis pipeline, ADR-0024).

A digest is a frozen, compact view of one event: its columns, category,
primary point, enrichment results (countries, actors) and report cluster.
Nothing here writes; other modules never read events tables directly.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Final

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.modules.events.digest_repository import DigestRepository
from worldnexus.modules.events.models import Event, EventEnrichment

MAX_RELATED: Final = 50


@dataclass(frozen=True, slots=True)
class EventDigest:
    id: uuid.UUID
    title: str
    description: str | None
    category: str
    subcategory: str | None
    status: str
    severity_level: str
    occurred_at: datetime
    occurred_until: datetime | None
    first_seen_at: datetime
    last_seen_at: datetime
    lat: float | None
    lon: float | None
    location_precision: str | None
    place_name: str | None
    country_codes: tuple[str, ...]
    primary_country_code: str | None
    organizations: tuple[str, ...]
    persons: tuple[str, ...]
    usable_for_proximity: bool
    cluster_id: uuid.UUID | None
    cluster_report_count: int | None
    source_record_ids: tuple[uuid.UUID, ...]


@dataclass(frozen=True, slots=True)
class ClusterPeer:
    """Another report and the deduplication engine's latest decision about the pair."""

    event_id: uuid.UUID
    same_cluster: bool
    outcome: str
    rule: str
    score: Decimal
    rationale: str
    engine_version: str


def _digest(row: tuple[Any, ...], records: dict[uuid.UUID, list[uuid.UUID]]) -> EventDigest:
    event: Event = row[0]
    enrichment: EventEnrichment | None = row[7]
    return EventDigest(
        id=event.id,
        title=event.title,
        description=event.description,
        category=row[1],
        subcategory=row[2] or (enrichment.subcategory if enrichment else None),
        status=event.status.value,
        severity_level=event.severity_level.value,
        occurred_at=event.occurred_at,
        occurred_until=event.occurred_until,
        first_seen_at=event.first_seen_at,
        last_seen_at=event.last_seen_at,
        lat=None if row[3] is None else float(row[3]),
        lon=None if row[4] is None else float(row[4]),
        location_precision=row[5].value if row[5] is not None else None,
        place_name=row[6],
        country_codes=tuple(enrichment.country_codes) if enrichment else (),
        primary_country_code=enrichment.primary_country_code if enrichment else None,
        organizations=tuple(enrichment.organizations) if enrichment else (),
        persons=tuple(enrichment.persons) if enrichment else (),
        usable_for_proximity=bool(enrichment and enrichment.usable_for_proximity),
        cluster_id=row[8],
        cluster_report_count=row[9],
        source_record_ids=tuple(records.get(event.id, [])),
    )


async def event_digests(
    session: AsyncSession, event_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, EventDigest]:
    """Digests of the given events that exist, by id."""
    repository = DigestRepository(session)
    ids = sorted(set(event_ids))
    rows = await repository.rows_for_events(ids)
    records = await repository.source_record_ids(ids)
    return {row[0].id: _digest(row, records) for row in rows}


async def event_digests_for_records(
    session: AsyncSession, record_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[EventDigest]]:
    """Source record id -> digests of the events created or updated from it."""
    repository = DigestRepository(session)
    links = await repository.events_for_records(sorted(set(record_ids)))
    digests = await event_digests(session, [e for ids in links.values() for e in ids])
    return {
        record_id: [digests[e] for e in event_ids if e in digests]
        for record_id, event_ids in links.items()
    }


async def cluster_peers(session: AsyncSession, event_id: uuid.UUID) -> list[ClusterPeer]:
    """Every report the deduplication engine compared with ``event_id`` (latest decision
    per pair), and whether it shares the event's cluster now. Members of the cluster with
    no direct decision (joined through another member) are included as ``same_cluster``
    with outcome ``grouped_via_cluster``."""
    repository = DigestRepository(session)
    members = set(await repository.cluster_member_ids(event_id))
    peers: dict[uuid.UUID, ClusterPeer] = {}
    for row in await repository.cluster_decisions(event_id):
        other = row[1] if row[0] == event_id else row[0]
        if other in peers:
            continue  # rows are newest first: keep the latest decision per pair
        peers[other] = ClusterPeer(
            event_id=other,
            same_cluster=other in members,
            outcome=row[2].value,
            rule=row[3].value,
            score=row[4],
            rationale=row[5],
            engine_version=row[6],
        )
    for member in sorted(members - peers.keys()):
        peers[member] = ClusterPeer(
            event_id=member,
            same_cluster=True,
            outcome="grouped_via_cluster",
            rule="cluster_membership",
            score=Decimal(0),
            rationale="in the same report group through another member",
            engine_version="",
        )
    return sorted(peers.values(), key=lambda peer: (not peer.same_cluster, str(peer.event_id)))


async def nearby_events(
    session: AsyncSession,
    digest: EventDigest,
    *,
    radius_km: float,
    window: timedelta,
    limit: int = MAX_RELATED,
) -> list[EventDigest]:
    """Events of any category whose primary point lies within ``radius_km`` of the
    digest's and that occurred within ``window`` of it. Empty if the digest has no
    point usable for proximity (country-precision or suspect points are not places)."""
    if not digest.usable_for_proximity or digest.lat is None or digest.lon is None:
        return []
    ids = await DigestRepository(session).nearby_event_ids(
        event_id=digest.id,
        lat=digest.lat,
        lon=digest.lon,
        radius_m=radius_km * 1000,
        start=digest.occurred_at - window,
        end=digest.occurred_at + window,
        limit=min(limit, MAX_RELATED),
    )
    found = await event_digests(session, ids)
    return [found[i] for i in ids if i in found]


async def events_sharing_actors(
    session: AsyncSession,
    digest: EventDigest,
    actors: Sequence[str],
    *,
    window: timedelta,
    limit: int = MAX_RELATED,
) -> list[EventDigest]:
    """Events naming any of ``actors`` (exact organization or person names, as enrichment
    stored them) that occurred within ``window`` of the digest's event."""
    ids = await DigestRepository(session).event_ids_sharing_actors(
        event_id=digest.id,
        actors=sorted(set(actors)),
        start=digest.occurred_at - window,
        end=digest.occurred_at + window,
        limit=min(limit, MAX_RELATED),
    )
    found = await event_digests(session, ids)
    return [found[i] for i in ids if i in found]


async def events_in_categories(
    session: AsyncSession,
    digest: EventDigest,
    *,
    categories: Sequence[str],
    start: datetime,
    end: datetime,
    countries: Sequence[str] | None = None,
    limit: int = MAX_RELATED,
) -> list[EventDigest]:
    """Events in any of the top-level ``categories`` that occurred between ``start`` and
    ``end``, newest first; with ``countries``, only events enrichment placed in one of
    them. Used to find candidates for cross-category correlation (ADR-0028)."""
    ids = await DigestRepository(session).event_ids_in_categories(
        event_id=digest.id,
        categories=sorted(set(categories)),
        countries=None if countries is None else sorted(set(countries)),
        start=start,
        end=end,
        limit=min(limit, MAX_RELATED),
    )
    found = await event_digests(session, ids)
    return [found[i] for i in ids if i in found]


__all__ = [
    "ClusterPeer",
    "EventDigest",
    "cluster_peers",
    "event_digests",
    "event_digests_for_records",
    "events_in_categories",
    "events_sharing_actors",
    "nearby_events",
]
