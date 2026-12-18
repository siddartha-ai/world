"""Data access for the events module, including spatial queries. Private to the module.

Spatial conventions: arguments are named ``lat``/``lon``; distances are metres
on the WGS 84 spheroid (PostGIS ``geography``); bounding boxes are lat/lon
rectangles and may cross the antimeridian (``min_lon > max_lon``).
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from geoalchemy2 import Geography, Geometry
from sqlalchemy import (
    ColumnElement,
    and_,
    delete,
    func,
    literal,
    or_,
    select,
    type_coerce,
    update,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, selectinload

from worldnexus.db.repository import Repository
from worldnexus.db.spatial import WGS84_SRID, geography_point, validate_lat_lon
from worldnexus.modules.events.models import (
    DedupDecision,
    Entity,
    EntityType,
    Event,
    EventCategory,
    EventCluster,
    EventClusterMember,
    EventEnrichment,
    EventEntity,
    EventEvidence,
    EventLocation,
    EventRelationship,
    EventSource,
    EventSourceRole,
    EventStatus,
    LocationPrecision,
    LocationRole,
    ProcessingStep,
)


@dataclass(frozen=True, slots=True)
class EventFilter:
    """Common non-spatial filters. Time bounds are half-open: ``[start, end)``."""

    start: datetime | None = None
    end: datetime | None = None
    category_id: uuid.UUID | None = None
    include_retracted: bool = False
    limit: int = 500


@dataclass(frozen=True, slots=True)
class BoundingBox:
    min_lat: float
    min_lon: float
    max_lat: float
    max_lon: float

    def __post_init__(self) -> None:
        validate_lat_lon(lat=self.min_lat, lon=self.min_lon)
        validate_lat_lon(lat=self.max_lat, lon=self.max_lon)
        if self.min_lat > self.max_lat:
            msg = "min_lat must not exceed max_lat"
            raise ValueError(msg)

    @property
    def crosses_antimeridian(self) -> bool:
        return self.min_lon > self.max_lon


def _point(*, lat: float, lon: float) -> ColumnElement[object]:
    """A bound ``geography`` point expression."""
    validate_lat_lon(lat=lat, lon=lon)
    return type_coerce(
        func.ST_SetSRID(func.ST_MakePoint(lon, lat), WGS84_SRID).cast(Geography), Geography
    )


def _location_geometry() -> ColumnElement[object]:
    # geometry(location) matches the expression index on (location::geometry).
    return type_coerce(func.geometry(EventLocation.location), Geometry)


def _envelope(
    min_lon: float, min_lat: float, max_lon: float, max_lat: float
) -> ColumnElement[bool]:
    return func.ST_Intersects(
        _location_geometry(), func.ST_MakeEnvelope(min_lon, min_lat, max_lon, max_lat, WGS84_SRID)
    )


class CategoryRepository(Repository[EventCategory]):
    model = EventCategory

    async def get_by_slug(self, slug: str) -> EventCategory | None:
        return await self.session.scalar(select(EventCategory).where(EventCategory.slug == slug))

    async def get_by_slugs(self, slugs: Sequence[str]) -> dict[str, EventCategory]:
        if not slugs:
            return {}
        statement = select(EventCategory).where(EventCategory.slug.in_(slugs))
        return {category.slug: category for category in await self.session.scalars(statement)}

    async def list_all(self) -> Sequence[EventCategory]:
        return (
            await self.session.scalars(select(EventCategory).order_by(EventCategory.slug))
        ).all()

    async def list_children(self, parent_id: uuid.UUID) -> Sequence[EventCategory]:
        statement = (
            select(EventCategory)
            .where(EventCategory.parent_id == parent_id)
            .order_by(EventCategory.slug)
        )
        return (await self.session.scalars(statement)).all()


class EventRepository(Repository[Event]):
    model = Event

    # --- writes -----------------------------------------------------------

    async def add_location(
        self,
        event: Event,
        *,
        lat: float,
        lon: float,
        precision: LocationPrecision,
        role: LocationRole,
        is_primary: bool = False,
        elevation_m: Decimal | None = None,
        place_name: str | None = None,
        country_id: uuid.UUID | None = None,
    ) -> EventLocation:
        location = EventLocation(
            event_id=event.id,
            location=geography_point(lat=lat, lon=lon),
            precision=precision,
            role=role,
            is_primary=is_primary,
            elevation_m=elevation_m,
            place_name=place_name,
            country_id=country_id,
        )
        self.session.add(location)
        await self.session.flush()
        return location

    async def add_evidence(self, evidence: EventEvidence) -> EventEvidence:
        self.session.add(evidence)
        await self.session.flush()
        return evidence

    async def link_source_record(
        self, event: Event, *, source_record_id: uuid.UUID, role: EventSourceRole
    ) -> EventSource:
        link = EventSource(event_id=event.id, source_record_id=source_record_id, role=role)
        self.session.add(link)
        await self.session.flush()
        return link

    async def clear_details(self, event_id: uuid.UUID) -> None:
        """Delete an event's locations, evidence and entity links before they are rewritten."""
        for model in (EventLocation, EventEvidence, EventEntity):
            await self.session.execute(delete(model).where(model.event_id == event_id))
        await self.session.flush()

    async def linked_source_record_ids(self, event_id: uuid.UUID) -> set[uuid.UUID]:
        statement = select(EventSource.source_record_id).where(EventSource.event_id == event_id)
        return set((await self.session.scalars(statement)).all())

    # --- reads ------------------------------------------------------------

    async def find_by_origin_record(self, source_record_id: uuid.UUID) -> Event | None:
        """The event created from this record, if any (at most one: ADR-0020)."""
        statement = (
            select(Event)
            .join(EventSource, EventSource.event_id == Event.id)
            .where(
                EventSource.source_record_id == source_record_id,
                EventSource.role == EventSourceRole.ORIGIN,
            )
        )
        return await self.session.scalar(statement)

    async def get_with_details(self, event_id: uuid.UUID) -> Event | None:
        """The event with its categories, locations, sources, entities and evidence loaded."""
        statement = (
            select(Event)
            .where(Event.id == event_id)
            .options(
                selectinload(Event.category),
                selectinload(Event.subcategory),
                selectinload(Event.evidence),
                selectinload(Event.locations),
                selectinload(Event.sources),
                selectinload(Event.entity_links).selectinload(EventEntity.entity),
            )
        )
        return await self.session.scalar(statement)

    async def location_lat_lon(self, location_id: uuid.UUID) -> tuple[float, float] | None:
        """``(lat, lon)`` of a stored location."""
        geometry = _location_geometry()
        statement = select(func.ST_Y(geometry), func.ST_X(geometry)).where(
            EventLocation.id == location_id
        )
        row = (await self.session.execute(statement)).one_or_none()
        return None if row is None else (float(row[0]), float(row[1]))

    async def find_by_source_record(self, source_record_id: uuid.UUID) -> Sequence[Event]:
        statement = (
            select(Event)
            .join(EventSource, EventSource.event_id == Event.id)
            .where(EventSource.source_record_id == source_record_id)
            .order_by(Event.occurred_at)
        )
        return (await self.session.scalars(statement)).all()

    async def list_by_time(self, filters: EventFilter) -> Sequence[Event]:
        """Events in a time window, newest first."""
        statement = (
            select(Event)
            .where(*self._conditions(filters))
            .order_by(Event.occurred_at.desc())
            .limit(filters.limit)
        )
        return (await self.session.scalars(statement)).all()

    async def list_in_bbox(self, bbox: BoundingBox, filters: EventFilter) -> Sequence[Event]:
        """Events with any location inside a lat/lon box, newest first."""
        if bbox.crosses_antimeridian:
            inside = or_(
                _envelope(bbox.min_lon, bbox.min_lat, 180.0, bbox.max_lat),
                _envelope(-180.0, bbox.min_lat, bbox.max_lon, bbox.max_lat),
            )
        else:
            inside = _envelope(bbox.min_lon, bbox.min_lat, bbox.max_lon, bbox.max_lat)
        located = select(EventLocation.event_id).where(inside)
        statement = (
            select(Event)
            .where(*self._conditions(filters), Event.id.in_(located))
            .order_by(Event.occurred_at.desc())
            .limit(filters.limit)
        )
        return (await self.session.scalars(statement)).all()

    async def list_within_radius(
        self, *, lat: float, lon: float, radius_m: float, filters: EventFilter
    ) -> Sequence[Event]:
        """Events with any location within ``radius_m`` metres of a point, newest first."""
        if radius_m <= 0:
            msg = "radius_m must be positive"
            raise ValueError(msg)
        located = select(EventLocation.event_id).where(
            func.ST_DWithin(EventLocation.location, _point(lat=lat, lon=lon), radius_m)
        )
        statement = (
            select(Event)
            .where(*self._conditions(filters), Event.id.in_(located))
            .order_by(Event.occurred_at.desc())
            .limit(filters.limit)
        )
        return (await self.session.scalars(statement)).all()

    async def nearest(
        self, *, lat: float, lon: float, filters: EventFilter
    ) -> Sequence[tuple[Event, float]]:
        """Events ordered by distance of their primary location, with distance in metres."""
        point = _point(lat=lat, lon=lon)
        distance = func.ST_Distance(EventLocation.location, point)
        statement = (
            select(Event, distance.label("distance_m"))
            .join(
                EventLocation,
                and_(EventLocation.event_id == Event.id, EventLocation.is_primary.is_(True)),
            )
            .where(*self._conditions(filters))
            # <-> is the index-assisted KNN operator for geography.
            .order_by(EventLocation.location.op("<->")(point))
            .limit(filters.limit)
        )
        rows = (await self.session.execute(statement)).all()
        return [(event, float(distance_m)) for event, distance_m in rows]

    async def related(self, event_id: uuid.UUID) -> Sequence[EventRelationship]:
        """Relationships in either direction, with both events loaded."""
        statement = (
            select(EventRelationship)
            .where(
                or_(
                    EventRelationship.from_event_id == event_id,
                    EventRelationship.to_event_id == event_id,
                )
            )
            .options(
                selectinload(EventRelationship.from_event),
                selectinload(EventRelationship.to_event),
            )
            .order_by(EventRelationship.created_at)
        )
        return (await self.session.scalars(statement)).all()

    @staticmethod
    def _conditions(filters: EventFilter) -> list[ColumnElement[bool]]:
        if filters.limit <= 0:
            msg = "limit must be positive"
            raise ValueError(msg)
        conditions: list[ColumnElement[bool]] = []
        if filters.start is not None:
            conditions.append(Event.occurred_at >= filters.start)
        if filters.end is not None:
            conditions.append(Event.occurred_at < filters.end)
        if filters.category_id is not None:
            conditions.append(Event.category_id == filters.category_id)
        if not filters.include_retracted:
            conditions.append(Event.status != EventStatus.RETRACTED)
        return conditions


class EntityRepository(Repository[Entity]):
    model = Entity

    async def get_by_wikidata_id(self, wikidata_id: str) -> Entity | None:
        return await self.session.scalar(select(Entity).where(Entity.wikidata_id == wikidata_id))

    async def find_by_type_and_name(self, entity_type: EntityType, name: str) -> Entity | None:
        """The oldest entity of this type whose name matches case-insensitively."""
        statement = (
            select(Entity)
            .where(Entity.entity_type == entity_type, func.lower(Entity.name) == name.lower())
            .order_by(Entity.created_at, Entity.id)
            .limit(1)
        )
        return await self.session.scalar(statement)

    async def link_to_event(self, link: EventEntity) -> EventEntity:
        self.session.add(link)
        await self.session.flush()
        return link

    async def list_for_event(self, event_id: uuid.UUID) -> Sequence[EventEntity]:
        statement = (
            select(EventEntity)
            .where(EventEntity.event_id == event_id)
            .options(selectinload(EventEntity.entity))
            .order_by(EventEntity.created_at)
        )
        return (await self.session.scalars(statement)).all()


# --- enrichment, deduplication and processing history (ADR-0021) --------------------


@dataclass(frozen=True, slots=True)
class CandidateRow:
    """An enriched event that might report the same thing as the one being processed."""

    event_id: uuid.UUID
    category: str
    occurred_at: datetime
    enrichment: EventEnrichment
    lat: float | None
    lon: float | None
    precision: LocationPrecision | None


@dataclass(frozen=True, slots=True)
class CandidateQuery:
    """Where to look for candidates. Time bounds are inclusive."""

    event_id: uuid.UUID
    category_id: uuid.UUID
    start: datetime
    end: datetime
    title_key: str
    identifiers: Sequence[str]
    country_codes: Sequence[str]
    # A point and radius when the event has one usable for proximity; otherwise
    # reports sharing a country are also fetched, only to record why they differ.
    lat: float | None = None
    lon: float | None = None
    radius_m: float | None = None
    limit: int = 25


class EnrichmentRepository(Repository[EventEnrichment]):
    model = EventEnrichment

    async def upsert(self, event_id: uuid.UUID, values: dict[str, object]) -> None:
        """Insert or replace the enrichment row of ``event_id``."""
        statement = pg_insert(EventEnrichment).values(event_id=event_id, **values)
        statement = statement.on_conflict_do_update(
            index_elements=[EventEnrichment.event_id], set_=values
        )
        await self.session.execute(statement)
        await self.session.flush()

    async def get_for_event(self, event_id: uuid.UUID) -> EventEnrichment | None:
        return await self.session.scalar(
            select(EventEnrichment).where(EventEnrichment.event_id == event_id)
        )

    async def find_candidates(self, query: CandidateQuery) -> list[CandidateRow]:
        """Enriched, non-retracted events of the same category in the time window that
        are near the point, share the normalized title or a provider identifier (or,
        without a usable point, share a country). Nearest in time first."""
        primary = aliased(EventLocation)
        geometry = type_coerce(func.geometry(primary.location), Geometry)
        matches: list[ColumnElement[bool]] = [EventEnrichment.title_key == query.title_key]
        if query.identifiers:
            matches.append(EventEnrichment.identifiers.overlap(list(query.identifiers)))
        if query.lat is not None and query.lon is not None and query.radius_m is not None:
            matches.append(
                func.ST_DWithin(
                    primary.location, _point(lat=query.lat, lon=query.lon), query.radius_m
                )
            )
        elif query.country_codes:
            matches.append(EventEnrichment.country_codes.overlap(list(query.country_codes)))
        statement = (
            select(
                Event.id,
                EventCategory.slug,
                Event.occurred_at,
                EventEnrichment,
                func.ST_Y(geometry),
                func.ST_X(geometry),
                primary.precision,
            )
            .join(EventEnrichment, EventEnrichment.event_id == Event.id)
            .join(EventCategory, EventCategory.id == Event.category_id)
            .outerjoin(primary, and_(primary.event_id == Event.id, primary.is_primary))
            .where(
                Event.id != query.event_id,
                Event.category_id == query.category_id,
                Event.status != EventStatus.RETRACTED,
                Event.occurred_at.between(query.start, query.end),
                or_(*matches),
            )
            .order_by(
                func.abs(
                    func.extract("epoch", Event.occurred_at)
                    - func.extract("epoch", literal(query.start + (query.end - query.start) / 2))
                ),
                Event.id,
            )
            .limit(query.limit)
        )
        return [
            CandidateRow(
                event_id=row[0],
                category=row[1],
                occurred_at=row[2],
                enrichment=row[3],
                lat=None if row[4] is None else float(row[4]),
                lon=None if row[5] is None else float(row[5]),
                precision=row[6],
            )
            for row in (await self.session.execute(statement)).all()
        ]


class ClusterRepository(Repository[EventCluster]):
    model = EventCluster

    async def membership(self, event_id: uuid.UUID) -> EventClusterMember | None:
        return await self.session.scalar(
            select(EventClusterMember).where(EventClusterMember.event_id == event_id)
        )

    async def memberships(self, event_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, uuid.UUID]:
        """event id -> cluster id, for the events that have one."""
        if not event_ids:
            return {}
        statement = select(EventClusterMember.event_id, EventClusterMember.cluster_id).where(
            EventClusterMember.event_id.in_(event_ids)
        )
        return {row[0]: row[1] for row in (await self.session.execute(statement)).all()}

    async def member_ids(self, cluster_id: uuid.UUID) -> list[uuid.UUID]:
        statement = (
            select(EventClusterMember.event_id)
            .where(EventClusterMember.cluster_id == cluster_id)
            .order_by(EventClusterMember.event_id)
        )
        return list((await self.session.scalars(statement)).all())

    async def create_for(self, event: Event) -> EventCluster:
        """A new cluster whose only member is ``event`` (moved out of any cluster it was in;
        the caller refreshes that one)."""
        cluster = await self.add(
            EventCluster(
                category_id=event.category_id,
                representative_event_id=event.id,
                report_count=1,
                first_occurred_at=event.occurred_at,
                first_seen_at=event.first_seen_at,
                last_seen_at=event.last_seen_at,
            )
        )
        await self.move(event.id, cluster.id, None)
        return cluster

    async def move(
        self, event_id: uuid.UUID, cluster_id: uuid.UUID, decision_id: uuid.UUID | None
    ) -> uuid.UUID | None:
        """Put ``event_id`` in ``cluster_id``. Returns the cluster it left, if any."""
        member = await self.membership(event_id)
        if member is None:
            self.session.add(
                EventClusterMember(
                    cluster_id=cluster_id, event_id=event_id, decision_id=decision_id
                )
            )
            await self.session.flush()
            return None
        previous = member.cluster_id
        member.cluster_id = cluster_id
        member.decision_id = decision_id
        await self.session.flush()
        return previous

    async def refresh(self, cluster_id: uuid.UUID) -> None:
        """Recompute a cluster's counts, times and representative; delete it if empty."""
        members = (
            select(Event.id, Event.occurred_at, Event.first_seen_at, Event.last_seen_at)
            .join(EventClusterMember, EventClusterMember.event_id == Event.id)
            .where(EventClusterMember.cluster_id == cluster_id)
            .subquery()
        )
        stats = (
            await self.session.execute(
                select(
                    func.count(),
                    func.min(members.c.occurred_at),
                    func.min(members.c.first_seen_at),
                    func.max(members.c.last_seen_at),
                )
            )
        ).one()
        if stats[0] == 0:
            await self.session.execute(delete(EventCluster).where(EventCluster.id == cluster_id))
            await self.session.flush()
            return
        representative = await self.session.scalar(
            select(members.c.id).order_by(members.c.first_seen_at, members.c.id).limit(1)
        )
        await self.session.execute(
            update(EventCluster)
            .where(EventCluster.id == cluster_id)
            .values(
                report_count=stats[0],
                first_occurred_at=stats[1],
                first_seen_at=stats[2],
                last_seen_at=stats[3],
                representative_event_id=representative,
            )
        )
        await self.session.flush()

    async def touch_last_seen(self, event_id: uuid.UUID, seen_at: datetime) -> None:
        """Raise the event's cluster's ``last_seen_at`` to ``seen_at`` if it is later."""
        cluster_ids = select(EventClusterMember.cluster_id).where(
            EventClusterMember.event_id == event_id
        )
        await self.session.execute(
            update(EventCluster)
            .where(EventCluster.id.in_(cluster_ids))
            .values(last_seen_at=func.greatest(EventCluster.last_seen_at, seen_at))
        )
        await self.session.flush()


class DedupDecisionRepository(Repository[DedupDecision]):
    model = DedupDecision

    async def for_event(self, event_id: uuid.UUID) -> Sequence[DedupDecision]:
        statement = (
            select(DedupDecision)
            .where(
                or_(
                    DedupDecision.event_id == event_id, DedupDecision.candidate_event_id == event_id
                )
            )
            .order_by(DedupDecision.created_at, DedupDecision.id)
        )
        return (await self.session.scalars(statement)).all()


class ProcessingStepRepository(Repository[ProcessingStep]):
    model = ProcessingStep

    async def for_event(self, event_id: uuid.UUID) -> Sequence[ProcessingStep]:
        statement = (
            select(ProcessingStep)
            .where(ProcessingStep.event_id == event_id)
            .order_by(ProcessingStep.created_at, ProcessingStep.id)
        )
        return (await self.session.scalars(statement)).all()


async def mark_seen(session: AsyncSession, event_id: uuid.UUID, seen_at: datetime) -> None:
    """Raise an event's ``last_seen_at`` to ``seen_at`` if later (never below first_seen_at)."""
    await session.execute(
        update(Event)
        .where(Event.id == event_id)
        .values(last_seen_at=func.greatest(Event.last_seen_at, Event.first_seen_at, seen_at))
    )
    await session.flush()


async def events_without_enrichment(
    session: AsyncSession, *, limit: int, include_stale_version: str | None = None
) -> list[uuid.UUID]:
    """Non-retracted events with no enrichment row (or an older version), oldest first."""
    statement = (
        select(Event.id)
        .outerjoin(EventEnrichment, EventEnrichment.event_id == Event.id)
        .where(Event.status != EventStatus.RETRACTED)
    )
    if include_stale_version is not None:
        statement = statement.where(
            or_(
                EventEnrichment.id.is_(None),
                EventEnrichment.version != include_stale_version,
            )
        )
    else:
        statement = statement.where(EventEnrichment.id.is_(None))
    statement = statement.order_by(Event.occurred_at, Event.id).limit(limit)
    return list((await session.scalars(statement)).all())
