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
from sqlalchemy import ColumnElement, and_, delete, func, or_, select, type_coerce
from sqlalchemy.orm import selectinload

from worldnexus.db.repository import Repository
from worldnexus.db.spatial import WGS84_SRID, geography_point, validate_lat_lon
from worldnexus.modules.events.models import (
    Entity,
    EntityType,
    Event,
    EventCategory,
    EventEntity,
    EventEvidence,
    EventLocation,
    EventRelationship,
    EventSource,
    EventSourceRole,
    EventStatus,
    LocationPrecision,
    LocationRole,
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
