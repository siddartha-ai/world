"""Read queries behind the events API: filtered lists, globe points and detail.

Private to the module. Filters are applied in SQL; nothing loads every event.
Keyset pagination orders by ``(occurred_at, id)``, which is unique.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Final

from geoalchemy2 import Geometry
from sqlalchemy import (
    ColumnElement,
    ScalarSelect,
    Select,
    Subquery,
    and_,
    case,
    exists,
    false,
    func,
    or_,
    select,
    tuple_,
    type_coerce,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, selectinload

from worldnexus.modules.events.models import (
    Event,
    EventCategory,
    EventCluster,
    EventClusterMember,
    EventEnrichment,
    EventLocation,
    EventSource,
    EventSourceRole,
    EventStatus,
    LocationPrecision,
    LocationStatus,
    SeverityLevel,
)
from worldnexus.modules.events.repository import BoundingBox

_Category = aliased(EventCategory, name="category")
_Subcategory = aliased(EventCategory, name="subcategory")
_Primary = aliased(EventLocation, name="primary_location")
# A separate alias for EXISTS checks, so they never correlate with the outer join.
_HasPrimary = aliased(EventLocation, name="has_primary")
_Enriched = aliased(EventEnrichment, name="enriched")
# Joined for per-source counts; the source filter's EXISTS uses EventSource itself.
_Origin = aliased(EventSource, name="origin_link")


# Least to most severe; "unknown" says nothing about severity, so it ranks lowest.
SEVERITY_ORDER: Final = (
    SeverityLevel.UNKNOWN,
    SeverityLevel.MINOR,
    SeverityLevel.MODERATE,
    SeverityLevel.SEVERE,
    SeverityLevel.EXTREME,
)


@dataclass(frozen=True, slots=True)
class EventQuery:
    """Filters for event lists and globe points. Empty collections mean "any"."""

    text: str | None = None
    category_ids: Sequence[uuid.UUID] = ()
    country_ids: Sequence[uuid.UUID] = ()
    country_codes: Sequence[str] = ()
    severities: Sequence[SeverityLevel] = ()
    # A subquery of source record ids (from the sources module), or None for any source.
    source_record_ids: Select[uuid.UUID] | None = None
    start: datetime | None = None
    end: datetime | None = None
    bbox: BoundingBox | None = None
    # Only events first stored after this time, whenever they occurred.
    first_seen_after: datetime | None = None
    # Lower bound on the source's own severity value (earthquake magnitude, ADR-0034).
    min_severity_native: Decimal | None = None
    statuses: Sequence[EventStatus] = (EventStatus.ACTIVE, EventStatus.RESOLVED)
    # Country filters were given but matched no known country: match nothing.
    match_nothing: bool = False


@dataclass(frozen=True, slots=True)
class Cursor:
    occurred_at: datetime
    event_id: uuid.UUID


@dataclass(frozen=True, slots=True)
class SummaryRow:
    event: Event
    category_slug: str
    category_name: str
    subcategory_slug: str | None
    subcategory_name: str | None
    lat: float | None
    lon: float | None
    precision: str | None
    place_name: str | None
    derived_country_code: str | None
    derived_country_method: str | None
    origin_record_id: uuid.UUID | None


@dataclass(frozen=True, slots=True)
class PointRow:
    """One drawable event: only the columns a globe marker needs (no ORM entities)."""

    event_id: uuid.UUID
    title: str
    category_slug: str
    subcategory_slug: str | None
    severity: SeverityLevel
    occurred_at: datetime
    lat: float
    lon: float
    precision: LocationPrecision
    place_name: str | None
    source_slug: str | None


@dataclass(frozen=True, slots=True)
class StatsRows:
    total: int
    earthquakes: int
    countries: int
    # (slug, name, count), most events first
    by_category: list[tuple[str, str, int]]
    # (source slug, count, latest last_seen_at)
    by_source: list[tuple[str, int, datetime]]
    # (bucket start, count), only non-empty buckets
    timeline: list[tuple[datetime, int]]


@dataclass(frozen=True, slots=True)
class DetailRows:
    summary: SummaryRow
    # (location, lat, lon)
    locations: list[tuple[EventLocation, float, float]] = field(default_factory=list)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _lat(location: type[EventLocation]) -> ColumnElement[float]:
    return func.ST_Y(type_coerce(func.geometry(location.location), Geometry))


def _lon(location: type[EventLocation]) -> ColumnElement[float]:
    return func.ST_X(type_coerce(func.geometry(location.location), Geometry))


def _bbox_condition(bbox: BoundingBox) -> ColumnElement[bool]:
    def envelope(min_lon: float, max_lon: float) -> ColumnElement[bool]:
        return func.ST_Intersects(
            type_coerce(func.geometry(EventLocation.location), Geometry),
            func.ST_MakeEnvelope(min_lon, bbox.min_lat, max_lon, bbox.max_lat, 4326),
        )

    inside = (
        or_(envelope(bbox.min_lon, 180.0), envelope(-180.0, bbox.max_lon))
        if bbox.crosses_antimeridian
        else envelope(bbox.min_lon, bbox.max_lon)
    )
    return Event.id.in_(select(EventLocation.event_id).where(inside))


def _origin_record_id() -> ScalarSelect[uuid.UUID]:
    return (
        select(EventSource.source_record_id)
        .where(EventSource.event_id == Event.id, EventSource.role == EventSourceRole.ORIGIN)
        .limit(1)
        .scalar_subquery()
    )


class EventReadRepository:
    """SQL for the read API. Returns rows; the service shapes them."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    @staticmethod
    def conditions(query: EventQuery) -> list[ColumnElement[bool]]:
        if query.match_nothing:
            return [false()]
        conditions: list[ColumnElement[bool]] = [Event.status.in_(query.statuses)]
        if query.text:
            pattern = f"%{_escape_like(query.text)}%"
            conditions.append(
                or_(
                    Event.title.ilike(pattern, escape="\\"),
                    Event.description.ilike(pattern, escape="\\"),
                )
            )
        if query.category_ids:
            conditions.append(
                or_(
                    Event.category_id.in_(query.category_ids),
                    Event.subcategory_id.in_(query.category_ids),
                )
            )
        if query.country_ids or query.country_codes:
            matches: list[ColumnElement[bool]] = []
            if query.country_ids:
                matches.append(Event.country_id.in_(query.country_ids))
            if query.country_codes:
                matches.append(
                    exists().where(
                        _Enriched.event_id == Event.id,
                        _Enriched.country_codes.overlap(list(query.country_codes)),
                    )
                )
            conditions.append(or_(*matches))
        if query.severities:
            conditions.append(Event.severity_level.in_(query.severities))
        if query.source_record_ids is not None:
            conditions.append(
                exists().where(
                    EventSource.event_id == Event.id,
                    EventSource.source_record_id.in_(query.source_record_ids),
                )
            )
        if query.start is not None:
            conditions.append(Event.occurred_at >= query.start)
        if query.end is not None:
            conditions.append(Event.occurred_at < query.end)
        if query.first_seen_after is not None:
            conditions.append(Event.first_seen_at > query.first_seen_after)
        if query.bbox is not None:
            conditions.append(_bbox_condition(query.bbox))
        if query.min_severity_native is not None:
            conditions.append(Event.severity_native >= query.min_severity_native)
        return conditions

    # Any: the row is a heterogeneous tuple, read positionally by _row().
    def _summary_select(self) -> Select[*tuple[Any, ...]]:
        return (
            select(
                Event,
                _Category.slug,
                _Category.name,
                _Subcategory.slug,
                _Subcategory.name,
                _lat(_Primary),
                _lon(_Primary),
                _Primary.precision,
                _Primary.place_name,
                EventEnrichment.primary_country_code,
                EventEnrichment.primary_country_method,
                _origin_record_id(),
            )
            .join(_Category, _Category.id == Event.category_id)
            .outerjoin(_Subcategory, _Subcategory.id == Event.subcategory_id)
            .outerjoin(_Primary, and_(_Primary.event_id == Event.id, _Primary.is_primary))
            .outerjoin(EventEnrichment, EventEnrichment.event_id == Event.id)
        )

    @staticmethod
    def _row(row: Sequence[object]) -> SummaryRow:
        values = list(row)
        event = values[0]
        if not isinstance(event, Event):  # pragma: no cover - query shape guarantees it
            msg = "expected an Event as the first column"
            raise TypeError(msg)
        return SummaryRow(
            event=event,
            category_slug=str(values[1]),
            category_name=str(values[2]),
            subcategory_slug=values[3] if isinstance(values[3], str) else None,
            subcategory_name=values[4] if isinstance(values[4], str) else None,
            lat=float(values[5]) if isinstance(values[5], int | float) else None,
            lon=float(values[6]) if isinstance(values[6], int | float) else None,
            precision=str(values[7]) if values[7] is not None else None,
            place_name=values[8] if isinstance(values[8], str) else None,
            derived_country_code=values[9] if isinstance(values[9], str) else None,
            derived_country_method=str(values[10]) if values[10] is not None else None,
            origin_record_id=values[11] if isinstance(values[11], uuid.UUID) else None,
        )

    async def first_seen_after(
        self,
        query: EventQuery,
        *,
        after: tuple[datetime, uuid.UUID],
        until: tuple[datetime, uuid.UUID] | None = None,
        exclude: Sequence[uuid.UUID] = (),
        limit: int,
    ) -> list[SummaryRow]:
        """Up to ``limit`` events with ``(first_seen_at, id)`` after ``after`` and at or
        before ``until``, minus ``exclude``, oldest first: the event stream's feed
        (ADR-0034)."""
        key = tuple_(Event.first_seen_at, Event.id)
        statement = self._summary_select().where(*self.conditions(query), key > tuple_(*after))
        if until is not None:
            statement = statement.where(key <= tuple_(*until))
        if exclude:
            statement = statement.where(Event.id.not_in(exclude))
        statement = statement.order_by(Event.first_seen_at.asc(), Event.id.asc()).limit(limit)
        rows = await self.session.execute(statement)
        return [self._row(r) for r in rows]

    async def page(
        self, query: EventQuery, *, newest_first: bool, after: Cursor | None, limit: int
    ) -> list[SummaryRow]:
        """Up to ``limit`` rows after the cursor, in ``(occurred_at, id)`` order."""
        statement = self._summary_select().where(*self.conditions(query))
        key = tuple_(Event.occurred_at, Event.id)
        if after is not None:
            bound = tuple_(after.occurred_at, after.event_id)
            statement = statement.where(key < bound if newest_first else key > bound)
        if newest_first:
            statement = statement.order_by(Event.occurred_at.desc(), Event.id.desc())
        else:
            statement = statement.order_by(Event.occurred_at.asc(), Event.id.asc())
        rows = await self.session.execute(statement.limit(limit))
        return [self._row(r) for r in rows]

    @staticmethod
    def _point_conditions() -> list[ColumnElement[bool]]:
        """Events drawable on the globe: a primary point that enrichment did not flag."""
        return [
            exists().where(_HasPrimary.event_id == Event.id, _HasPrimary.is_primary),
            ~exists().where(
                _Enriched.event_id == Event.id,
                _Enriched.location_status == LocationStatus.SUSPECT,
            ),
        ]

    async def points(
        self, query: EventQuery, *, limit: int, record_sources: Subquery
    ) -> tuple[list[PointRow], int]:
        """The newest ``limit`` drawable events, and how many match in total.

        Selects plain columns rather than entities: building thousands of ORM
        objects cost more than the SQL itself (docs/deployment/performance.md).
        """
        conditions = [*self.conditions(query), *self._point_conditions()]
        total = await self.session.scalar(
            select(func.count()).select_from(Event).where(*conditions)
        )
        origin_source = (
            select(record_sources.c.source_slug)
            .join(EventSource, EventSource.source_record_id == record_sources.c.record_id)
            .where(EventSource.event_id == Event.id, EventSource.role == EventSourceRole.ORIGIN)
            .limit(1)
            .scalar_subquery()
        )
        statement = (
            select(
                Event.id,
                Event.title,
                _Category.slug,
                _Subcategory.slug,
                Event.severity_level,
                Event.occurred_at,
                _lat(_Primary),
                _lon(_Primary),
                _Primary.precision,
                _Primary.place_name,
                origin_source,
            )
            .join(_Category, _Category.id == Event.category_id)
            .outerjoin(_Subcategory, _Subcategory.id == Event.subcategory_id)
            .join(_Primary, and_(_Primary.event_id == Event.id, _Primary.is_primary))
            .where(*conditions)
            .order_by(Event.occurred_at.desc(), Event.id.desc())
            .limit(limit)
        )
        rows = await self.session.execute(statement)
        return [PointRow(*row) for row in rows], int(total or 0)

    async def detail(self, event_id: uuid.UUID) -> DetailRows | None:
        statement = (
            self._summary_select()
            .where(Event.id == event_id)
            .options(selectinload(Event.evidence), selectinload(Event.sources))
        )
        row = (await self.session.execute(statement)).first()
        if row is None:
            return None
        locations = await self.session.execute(
            select(EventLocation, _lat(EventLocation), _lon(EventLocation))
            .where(EventLocation.event_id == event_id)
            .order_by(EventLocation.is_primary.desc(), EventLocation.created_at)
        )
        return DetailRows(
            summary=self._row(row),
            locations=[(loc, float(lat), float(lon)) for loc, lat, lon in locations],
        )

    async def categories(self) -> Sequence[EventCategory]:
        statement = select(EventCategory).order_by(EventCategory.name)
        return (await self.session.scalars(statement)).all()

    async def category_id(self, slug: str) -> uuid.UUID | None:
        return await self.session.scalar(select(EventCategory.id).where(EventCategory.slug == slug))

    async def stats(
        self,
        query: EventQuery,
        *,
        earthquake_id: uuid.UUID | None,
        record_sources: Subquery,
        bucket: timedelta,
    ) -> StatsRows:
        """Counts for the dashboard over events matching ``query`` (window included)."""
        conditions = self.conditions(query)
        is_quake = Event.subcategory_id == earthquake_id if earthquake_id else false()
        totals = (
            await self.session.execute(
                select(
                    func.count(Event.id),
                    func.count(Event.id).filter(is_quake),
                    func.count(func.distinct(EventEnrichment.primary_country_code)),
                )
                .select_from(Event)
                .outerjoin(EventEnrichment, EventEnrichment.event_id == Event.id)
                .where(*conditions)
            )
        ).one()
        count = func.count(Event.id)
        by_category = await self.session.execute(
            select(_Category.slug, _Category.name, count)
            .select_from(Event)
            .join(_Category, _Category.id == Event.category_id)
            .where(*conditions)
            .group_by(_Category.slug, _Category.name)
            .order_by(count.desc(), _Category.slug)
        )
        events = func.count(func.distinct(Event.id))
        by_source = await self.session.execute(
            select(record_sources.c.source_slug, events, func.max(Event.last_seen_at))
            .select_from(Event)
            .join(
                _Origin,
                and_(_Origin.event_id == Event.id, _Origin.role == EventSourceRole.ORIGIN),
            )
            .join(record_sources, record_sources.c.record_id == _Origin.source_record_id)
            .where(*conditions)
            .group_by(record_sources.c.source_slug)
            .order_by(events.desc(), record_sources.c.source_slug)
        )
        timeline: list[tuple[datetime, int]] = []
        if query.start is not None:
            bucket_start = func.date_bin(bucket, Event.occurred_at, query.start)
            rows = await self.session.execute(
                select(bucket_start, count)
                .select_from(Event)
                .where(*conditions)
                .group_by(bucket_start)
                .order_by(bucket_start)
            )
            timeline = [(start, int(n)) for start, n in rows]
        return StatsRows(
            total=int(totals[0]),
            earthquakes=int(totals[1]),
            countries=int(totals[2]),
            by_category=[(str(a), str(b), int(c)) for a, b, c in by_category],
            by_source=[(str(a), int(b), c) for a, b, c in by_source],
            timeline=timeline,
        )

    async def active_count(
        self, query: EventQuery, *, category_id: uuid.UUID | None, as_of: datetime
    ) -> int:
        """Active events in ``category_id`` whose period has not ended at ``as_of``.

        ``query``'s time window is ignored: an alert issued last week that is still
        running counts, and so does a forecast for tomorrow.
        """
        if category_id is None:
            return 0
        conditions = self.conditions(
            replace(query, start=None, end=None, statuses=(EventStatus.ACTIVE,))
        )
        total = await self.session.scalar(
            select(func.count(Event.id)).where(
                *conditions,
                Event.category_id == category_id,
                func.coalesce(Event.occurred_until, Event.occurred_at) >= as_of,
            )
        )
        return int(total or 0)

    async def cluster_of(self, event_id: uuid.UUID) -> EventCluster | None:
        return await self.session.scalar(
            select(EventCluster)
            .join(EventClusterMember, EventClusterMember.cluster_id == EventCluster.id)
            .where(EventClusterMember.event_id == event_id)
        )

    async def cluster_members(
        self, cluster_id: uuid.UUID, *, exclude: uuid.UUID, limit: int
    ) -> list[SummaryRow]:
        """Other listed events in the cluster, newest first."""
        statement = (
            self._summary_select()
            .join(EventClusterMember, EventClusterMember.event_id == Event.id)
            .where(
                EventClusterMember.cluster_id == cluster_id,
                Event.id != exclude,
                *self.conditions(EventQuery()),
            )
            .order_by(Event.occurred_at.desc(), Event.id.desc())
            .limit(limit)
        )
        return [self._row(r) for r in await self.session.execute(statement)]

    async def notable(self, query: EventQuery, *, limit: int) -> list[tuple[uuid.UUID, int]]:
        """``(event id, reports grouped with it)``, one event per cluster: most severe
        first, then most reports, then newest."""
        severity = case(
            {level: rank for rank, level in enumerate(SEVERITY_ORDER)},
            value=Event.severity_level,
        )
        reports = func.coalesce(EventCluster.report_count, 1)
        order = (severity.desc(), reports.desc(), Event.occurred_at.desc(), Event.id.desc())
        ranked = (
            select(
                Event.id.label("event_id"),
                reports.label("reports"),
                func.row_number().over(order_by=order).label("position"),
                func.row_number()
                .over(partition_by=func.coalesce(EventCluster.id, Event.id), order_by=order)
                .label("in_cluster"),
            )
            .outerjoin(EventClusterMember, EventClusterMember.event_id == Event.id)
            .outerjoin(EventCluster, EventCluster.id == EventClusterMember.cluster_id)
            .where(*self.conditions(query))
            .subquery()
        )
        rows = await self.session.execute(
            select(ranked.c.event_id, ranked.c.reports)
            .where(ranked.c.in_cluster == 1)
            .order_by(ranked.c.position)
            .limit(limit)
        )
        return [(event_id, reports) for event_id, reports in rows]

    async def event_exists(self, event_id: uuid.UUID) -> bool:
        found = await self.session.scalar(select(Event.id).where(Event.id == event_id))
        return found is not None

    async def sources_with_events(self, record_sources: Subquery) -> list[str]:
        """Slugs of sources that first reported at least one listed event."""
        statement = (
            select(record_sources.c.source_slug)
            .select_from(Event)
            .join(
                _Origin,
                and_(_Origin.event_id == Event.id, _Origin.role == EventSourceRole.ORIGIN),
            )
            .join(record_sources, record_sources.c.record_id == _Origin.source_record_id)
            .where(*self.conditions(EventQuery()))
            .distinct()
        )
        return sorted(str(slug) for slug in await self.session.scalars(statement))

    async def histogram(
        self, query: EventQuery, *, origin: datetime, step: timedelta
    ) -> list[tuple[datetime, str, int]]:
        """(bucket start, top-level category slug, events) for matching events, buckets of
        ``step`` aligned to ``origin`` by occurrence time. Grouped in SQL."""
        bucket = func.date_bin(step, Event.occurred_at, origin).label("bucket")
        statement = (
            select(bucket, _Category.slug, func.count())
            .join(_Category, _Category.id == Event.category_id)
            .where(*self.conditions(query))
            .group_by(bucket, _Category.slug)
            .order_by(bucket)
        )
        rows = await self.session.execute(statement)
        return [(r[0], str(r[1]), int(r[2])) for r in rows]

    async def occurred_bounds(self, query: EventQuery) -> tuple[datetime | None, datetime | None]:
        """Earliest and latest occurrence time of matching events."""
        row = (
            await self.session.execute(
                select(func.min(Event.occurred_at), func.max(Event.occurred_at)).where(
                    *self.conditions(query)
                )
            )
        ).one()
        return row[0], row[1]

    async def count(self, query: EventQuery) -> int:
        total = await self.session.scalar(
            select(func.count()).select_from(Event).where(*self.conditions(query))
        )
        return int(total or 0)
