"""Global Impact Graph (ADR-0031): how a reported event may relate to countries,
organizations, places, industries and other events, built one node at a time.

Every edge comes from something stored, and says which kind of evidence it is:

- ``direct``: a source states it. The event's record names the organization, place
  or industry (``mentions``, quoted), the event's recorded location is in the country
  (``located_in``), or a correlation is *directly documented* by a quoted attribution.
- ``inferred``: rules derived it from shared time, place, names or categories
  (correlations labelled strongly supported or potential association, and the
  relationship stage's links). Not a statement that one caused the other.
- ``hypothetical``: a correlation labelled *hypothesis*: a weak signal to check.

The graph is expanded progressively: an event's neighbourhood is bounded; a country,
entity or industry (which can touch many events) is paged.
"""

import re
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.core.errors import AppError
from worldnexus.modules.analysis.country_profile import source_attribution
from worldnexus.modules.analysis.models import CorrelationLabel, EventCorrelation, EventLink
from worldnexus.modules.analysis.repository import (
    CorrelationRepository,
    ImpactRepository,
    LinkRepository,
    MentionRow,
)
from worldnexus.modules.analysis.schemas import (
    EvidenceClass,
    ImpactEdge,
    ImpactEventFacts,
    ImpactExpansion,
    ImpactNode,
    ImpactSeed,
    SourceAttribution,
)
from worldnexus.modules.events import (
    EventDigest,
    country_category_activity,
    country_events,
    event_digests,
    event_digests_for_records,
)
from worldnexus.modules.geo import countries_by_alpha2, get_country
from worldnexus.modules.sources import RecordSnapshot, record_snapshots

ENTITY_TYPES: Final = ("organization", "company", "location")
MENTION_TYPES: Final = (*ENTITY_TYPES, "industry")
MAX_EVENT_CORRELATIONS: Final = 25
MAX_EVENT_LINKS: Final = 15
MAX_EVENT_MENTIONS: Final = 25
DEFAULT_PAGE: Final = 15
MAX_PAGE: Final = 50
MAX_HUB_RECORDS: Final = 500  # records scanned for an entity or industry
MAX_HUB_OFFSET: Final = 500
MAX_SOURCES: Final = 3
MAX_KEY_LENGTH: Final = 300
QUOTE_RADIUS: Final = 90

CORRELATION_CLASS: Final[dict[CorrelationLabel, EvidenceClass]] = {
    CorrelationLabel.DIRECTLY_DOCUMENTED: "direct",
    CorrelationLabel.STRONGLY_SUPPORTED: "inferred",
    CorrelationLabel.POTENTIAL_ASSOCIATION: "inferred",
    CorrelationLabel.HYPOTHESIS: "hypothetical",
}


class ImpactNodeNotFoundError(AppError):
    status_code = 404
    title = "Graph node not found"
    code = "impact_node_not_found"


class InvalidImpactNodeError(AppError):
    status_code = 422
    title = "Invalid graph node id"
    code = "invalid_impact_node"


@dataclass(frozen=True, slots=True)
class NodeRef:
    kind: str  # event | country | industry | entity
    key: str  # uuid, alpha-2 code, or lower-cased name
    entity_type: str | None = None

    @property
    def id(self) -> str:
        if self.kind == "entity":
            return f"entity:{self.entity_type}:{self.key}"
        return f"{self.kind}:{self.key}"


def _clean_key(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().lower()


def parse_node_id(value: str) -> NodeRef:
    """Parse and normalize a node id; raises InvalidImpactNodeError."""
    kind, _, rest = value.partition(":")
    if kind == "event":
        try:
            return NodeRef("event", str(uuid.UUID(rest)))
        except ValueError:
            raise InvalidImpactNodeError("An event node id is event:<uuid>.") from None
    if kind == "country":
        code = rest.strip().upper()
        if not re.fullmatch(r"[A-Z]{2}", code):
            raise InvalidImpactNodeError("A country node id is country:<ISO alpha-2 code>.")
        return NodeRef("country", code)
    if kind == "industry":
        key = _clean_key(rest)
        if not key or len(key) > MAX_KEY_LENGTH:
            raise InvalidImpactNodeError("An industry node id is industry:<name>.")
        return NodeRef("industry", key)
    if kind == "entity":
        entity_type, _, name = rest.partition(":")
        key = _clean_key(name)
        if entity_type not in ENTITY_TYPES or not key or len(key) > MAX_KEY_LENGTH:
            raise InvalidImpactNodeError(
                "An entity node id is entity:<organization|company|location>:<name>."
            )
        return NodeRef("entity", key, entity_type)
    raise InvalidImpactNodeError("Node ids start with event:, country:, industry: or entity:.")


def mention_ref(entity_type: str, normalized: str) -> NodeRef:
    if entity_type == "industry":
        return NodeRef("industry", _clean_key(normalized))
    return NodeRef("entity", _clean_key(normalized), entity_type)


def quote_around(text: str, start: int | None, end: int | None) -> str | None:
    """The source text around a mention, trimmed to whole words, or None without a span."""
    if start is None or end is None or not text or start >= len(text):
        return None
    left, right = max(0, start - QUOTE_RADIUS), min(len(text), end + QUOTE_RADIUS)
    if left > 0:
        space = text.find(" ", left, start)
        left = space + 1 if space != -1 else left
    if right < len(text):
        space = text.rfind(" ", end, right)
        right = space if space != -1 else right
    snippet = text[left:right].strip()
    return ("…" if left > 0 else "") + snippet + ("…" if right < len(text) else "")


def _cursor(value: str | None) -> int:
    if not value:
        return 0
    if not value.isdigit() or int(value) > MAX_HUB_OFFSET:
        raise InvalidImpactNodeError("Invalid cursor.")
    return int(value)


def _next_cursor(offset: int, page: int, total: int) -> str | None:
    following = offset + page
    return str(following) if following < total and following <= MAX_HUB_OFFSET else None


# --- nodes and edges ------------------------------------------------------------------


def event_node(digest: EventDigest) -> ImpactNode:
    return ImpactNode(
        id=NodeRef("event", str(digest.id)).id,
        kind="event",
        label=digest.title,
        event=ImpactEventFacts(
            event_id=digest.id,
            category=digest.category,
            subcategory=digest.subcategory,
            severity_level=digest.severity_level,
            status=digest.status,
            occurred_at=digest.occurred_at,
            last_seen_at=digest.last_seen_at,
            place_name=digest.place_name,
            country_codes=list(digest.country_codes),
        ),
    )


def _country_node(code: str, name: str) -> ImpactNode:
    return ImpactNode(id=f"country:{code}", kind="country", label=name, country_code=code)


def _mention_node(ref: NodeRef, display: str) -> ImpactNode:
    return ImpactNode(
        id=ref.id,
        kind="industry" if ref.kind == "industry" else "entity",
        label=display,
        entity_type=ref.entity_type,
    )


def _sources(
    record_ids: Iterable[uuid.UUID], snapshots: dict[uuid.UUID, RecordSnapshot]
) -> list[SourceAttribution]:
    seen: list[SourceAttribution] = []
    for record_id in record_ids:
        if record_id in snapshots and len(seen) < MAX_SOURCES:
            seen.append(source_attribution(snapshots[record_id]))
    return seen


def location_edge(
    digest: EventDigest, code: str, name: str, snapshots: dict[uuid.UUID, RecordSnapshot]
) -> ImpactEdge:
    primary = digest.primary_country_code == code
    return ImpactEdge(
        id=f"located_in:{digest.id}:{code}",
        source=f"event:{digest.id}",
        target=f"country:{code}",
        relation="located_in",
        evidence_class="direct",
        confidence=None,
        explanation=(
            f"The event's recorded location is in {name}"
            + (" (its primary country)." if primary else ".")
            + " Placed by enrichment from the source's coordinates, place name or country code."
        ),
        sources=_sources(digest.source_record_ids, snapshots),
    )


def mention_edge(
    digest: EventDigest,
    ref: NodeRef,
    rows: Sequence[MentionRow],
    snapshots: dict[uuid.UUID, RecordSnapshot],
) -> ImpactEdge:
    """``rows``: every mention of the entity in the event's records (at least one)."""
    best = max(rows, key=lambda r: (not r.uncertain, r.confidence, r.char_start is not None))
    uncertain = all(r.uncertain for r in rows)
    kind = "industry" if ref.kind == "industry" else (ref.entity_type or "entity")
    explanation = (
        f"A report of this event names the {kind} “{best.surface_text}”"
        + (" (the extractor marked it uncertain)." if uncertain else ".")
        + f" Found by {best.method} extraction."
    )
    return ImpactEdge(
        id=f"mentions:{digest.id}:{ref.id}",
        source=f"event:{digest.id}",
        target=ref.id,
        relation="mentions",
        evidence_class="inferred" if uncertain else "direct",
        confidence=round(best.confidence, 4),
        explanation=explanation,
        quote=quote_around(best.text, best.char_start, best.char_end),
        sources=_sources(dict.fromkeys(r.source_record_id for r in rows), snapshots),
    )


def correlation_edge(
    row: EventCorrelation, snapshots: dict[uuid.UUID, RecordSnapshot]
) -> ImpactEdge:
    excerpt = row.evidence.get("attribution_excerpt")
    return ImpactEdge(
        id=f"correlation:{row.id}",
        source=f"event:{row.from_event_id}",
        target=f"event:{row.to_event_id}",
        relation=row.relation_type.value,
        evidence_class=CORRELATION_CLASS[row.label],
        label=row.label.value,
        confidence=float(row.confidence),
        explanation=row.explanation,
        quote=excerpt if isinstance(excerpt, str) and excerpt else None,
        sources=_sources(row.supporting_record_ids, snapshots),
        evaluated_at=row.evaluated_at,
    )


def link_edge(row: EventLink) -> ImpactEdge:
    return ImpactEdge(
        id=f"link:{row.id}",
        source=f"event:{row.from_event_id}",
        target=f"event:{row.to_event_id}",
        relation=row.link_type.value,
        evidence_class="inferred",
        confidence=float(row.score),
        explanation=row.rationale,
        sources=[],
        evaluated_at=row.created_at,
    )


# --- expansions -----------------------------------------------------------------------


async def _expand_event(session: AsyncSession, ref: NodeRef, now: datetime) -> ImpactExpansion:
    event_id = uuid.UUID(ref.key)
    found = await event_digests(session, [event_id])
    if event_id not in found:
        raise ImpactNodeNotFoundError("No event with this id.")
    digest = found[event_id]

    correlations = [
        row
        for row in await CorrelationRepository(session).for_events([event_id], active_only=True)
        if row.expires_at > now
    ][:MAX_EVENT_CORRELATIONS]
    links = list(await LinkRepository(session).for_event(event_id))[:MAX_EVENT_LINKS]
    mentions = await ImpactRepository(session).mentions(digest.source_record_ids, MENTION_TYPES)

    others = {r.from_event_id for r in correlations} | {r.to_event_id for r in correlations}
    others |= {r.from_event_id for r in links} | {r.to_event_id for r in links}
    others.discard(event_id)
    neighbours = await event_digests(session, sorted(others))

    by_ref: dict[str, tuple[NodeRef, list[MentionRow]]] = {}
    for row in mentions:
        mref = mention_ref(row.entity_type, row.normalized)
        by_ref.setdefault(mref.id, (mref, []))[1].append(row)
    picked = sorted(
        by_ref.values(),
        key=lambda item: (-max(r.confidence for r in item[1]), item[0].id),
    )[:MAX_EVENT_MENTIONS]

    record_ids = {*digest.source_record_ids}
    for correlation in correlations:
        record_ids.update(correlation.supporting_record_ids)
    snapshots = await record_snapshots(session, record_ids)
    names = {
        code: c.name
        for code, c in (await countries_by_alpha2(session, digest.country_codes)).items()
    }

    nodes: list[ImpactNode] = []
    edges: list[ImpactEdge] = []
    for code in digest.country_codes:
        name = names.get(code, code)
        nodes.append(_country_node(code, name))
        edges.append(location_edge(digest, code, name, snapshots))
    for mref, rows in picked:
        nodes.append(_mention_node(mref, rows[0].normalized))
        edges.append(mention_edge(digest, mref, rows, snapshots))
    for other in sorted(neighbours.values(), key=lambda d: (d.occurred_at, str(d.id))):
        nodes.append(event_node(other))
    edges.extend(
        correlation_edge(r, snapshots)
        for r in correlations
        if r.from_event_id in neighbours or r.to_event_id in neighbours
    )
    edges.extend(
        link_edge(r) for r in links if r.from_event_id in neighbours or r.to_event_id in neighbours
    )
    return ImpactExpansion(
        center=event_node(digest),
        nodes=nodes,
        edges=edges,
        total_neighbors=len(nodes),
        next_cursor=None,
        generated_at=now,
    )


async def _expand_country(
    session: AsyncSession, ref: NodeRef, now: datetime, *, days: int, limit: int, offset: int
) -> ImpactExpansion:
    country = await get_country(session, ref.key)
    if country is None:
        raise ImpactNodeNotFoundError("No ISO 3166-1 country with this code.")
    start = now - timedelta(days=days)
    total = sum(
        a.events for a in await country_category_activity(session, ref.key, start=start, end=now)
    )
    digests = await country_events(
        session, ref.key, start=start, end=now, limit=limit, offset=offset
    )
    snapshots = await record_snapshots(session, [r for d in digests for r in d.source_record_ids])
    return ImpactExpansion(
        center=_country_node(country.code, country.name),
        nodes=[event_node(d) for d in digests],
        edges=[location_edge(d, country.code, country.name, snapshots) for d in digests],
        total_neighbors=total,
        next_cursor=_next_cursor(offset, len(digests), total),
        generated_at=now,
    )


async def _expand_mentioned(
    session: AsyncSession, ref: NodeRef, now: datetime, *, days: int, limit: int, offset: int
) -> ImpactExpansion:
    types = ("industry",) if ref.kind == "industry" else (ref.entity_type or "organization",)
    repo = ImpactRepository(session)
    record_ids = await repo.records_mentioning(types, ref.key, limit=MAX_HUB_RECORDS)
    by_record = await event_digests_for_records(session, record_ids)
    start = now - timedelta(days=days)
    events: dict[uuid.UUID, EventDigest] = {}
    for digests in by_record.values():
        for d in digests:
            if start <= d.occurred_at <= now and d.status != "retracted":
                events.setdefault(d.id, d)
    ordered = sorted(events.values(), key=lambda d: (d.occurred_at, str(d.id)), reverse=True)
    page = ordered[offset : offset + limit]

    page_records = [r for d in page for r in d.source_record_ids]
    rows = [
        r
        for r in await repo.mentions(page_records, types)
        if mention_ref(r.entity_type, r.normalized).id == ref.id
    ]
    display = rows[0].normalized if rows else ref.key
    snapshots = await record_snapshots(session, page_records)
    edges: list[ImpactEdge] = []
    for d in page:
        mine = [r for r in rows if r.source_record_id in set(d.source_record_ids)]
        if mine:
            edges.append(mention_edge(d, ref, mine, snapshots))
    return ImpactExpansion(
        center=_mention_node(ref, display),
        nodes=[event_node(d) for d in page],
        edges=edges,
        total_neighbors=len(ordered),
        next_cursor=_next_cursor(offset, len(page), len(ordered)),
        generated_at=now,
    )


async def expand_node(
    session: AsyncSession,
    node_id: str,
    *,
    now: datetime,
    days: int = 90,
    limit: int = DEFAULT_PAGE,
    cursor: str | None = None,
) -> ImpactExpansion:
    """One node and its neighbours. Events: every bounded neighbour at once. Countries,
    entities and industries: their events in the last ``days``, newest first, a page of
    ``limit`` at a time (``cursor`` from the previous page)."""
    ref = parse_node_id(node_id)
    limit = max(1, min(limit, MAX_PAGE))
    if ref.kind == "event":
        return await _expand_event(session, ref, now)
    offset = _cursor(cursor)
    if ref.kind == "country":
        return await _expand_country(session, ref, now, days=days, limit=limit, offset=offset)
    return await _expand_mentioned(session, ref, now, days=days, limit=limit, offset=offset)


async def impact_seeds(
    session: AsyncSession, *, now: datetime, days: int = 90, limit: int = 12
) -> list[ImpactSeed]:
    """Starting points: recent events with the most active correlations."""
    counts = await ImpactRepository(session).most_correlated(now, limit=limit * 4)
    digests = await event_digests(session, [event_id for event_id, _ in counts])
    start = now - timedelta(days=days)
    seeds = [
        ImpactSeed(node=event_node(digests[event_id]), correlations=n)
        for event_id, n in counts
        if event_id in digests and digests[event_id].occurred_at >= start
    ]
    return seeds[:limit]


__all__ = [
    "DEFAULT_PAGE",
    "MAX_PAGE",
    "ImpactNodeNotFoundError",
    "InvalidImpactNodeError",
    "expand_node",
    "impact_seeds",
    "parse_node_id",
    "quote_around",
]
