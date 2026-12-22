"""Read-only aggregate queries about the events placed in one country (country profiles).

Private to the module. An event belongs to a country when enrichment lists the
country among its ``country_codes`` (ADR-0021). Retracted events are left out.
"""

import uuid
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import Subquery, and_, func, literal, select, type_coerce
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from worldnexus.modules.events.models import (
    Event,
    EventCategory,
    EventEnrichment,
    EventLocation,
    EventSource,
    EventSourceRole,
    EventStatus,
)


class CountryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _in_country(self, code: str, start: datetime, end: datetime) -> Any:
        # Any: a Select over events joined to their enrichment and category.
        return (
            select()
            .select_from(Event)
            .join(EventEnrichment, EventEnrichment.event_id == Event.id)
            .join(EventCategory, EventCategory.id == Event.category_id)
            .where(
                EventEnrichment.country_codes.contains([code]),
                Event.status != EventStatus.RETRACTED,
                Event.occurred_at >= start,
                Event.occurred_at < end,
            )
        )

    async def category_counts(
        self, code: str, start: datetime, end: datetime
    ) -> list[tuple[str, int, datetime | None, datetime | None]]:
        """(category, events, first occurred, latest last-seen) per top-level category."""
        statement = (
            self._in_country(code, start, end)
            .add_columns(
                EventCategory.slug,
                func.count(Event.id),
                func.min(Event.occurred_at),
                func.max(Event.last_seen_at),
            )
            .group_by(EventCategory.slug)
            .order_by(EventCategory.slug)
        )
        return [(r[0], int(r[1]), r[2], r[3]) for r in (await self.session.execute(statement))]

    async def event_ids(
        self,
        code: str,
        start: datetime,
        end: datetime,
        *,
        categories: Sequence[str] | None,
        limit: int,
        offset: int = 0,
    ) -> list[uuid.UUID]:
        """Newest events first (by occurrence), optionally only in ``categories``."""
        statement = self._in_country(code, start, end).add_columns(Event.id)
        if categories is not None:
            statement = statement.where(EventCategory.slug.in_(list(categories)))
        statement = (
            statement.order_by(Event.occurred_at.desc(), Event.id).offset(offset).limit(limit)
        )
        return list((await self.session.scalars(statement)).all())

    async def daily_counts(
        self, code: str, start: datetime, end: datetime
    ) -> list[tuple[date, str, int]]:
        """(UTC day, category, events) for every day and category with events."""
        day = func.date(func.timezone("UTC", Event.occurred_at))
        statement = (
            self._in_country(code, start, end)
            .add_columns(day, EventCategory.slug, func.count(Event.id))
            .group_by(day, EventCategory.slug)
            .order_by(day, EventCategory.slug)
        )
        return [(r[0], r[1], int(r[2])) for r in (await self.session.execute(statement))]

    async def co_countries(
        self, code: str, start: datetime, end: datetime, *, limit: int
    ) -> list[tuple[str, int]]:
        """Other countries named by the same events, with how many events name both."""
        other = func.unnest(EventEnrichment.country_codes).label("other")
        inner = self._in_country(code, start, end).add_columns(Event.id, other).subquery()
        statement = (
            select(inner.c.other, func.count(func.distinct(inner.c.id)))
            .where(inner.c.other != code)
            .group_by(inner.c.other)
            .order_by(func.count(func.distinct(inner.c.id)).desc(), inner.c.other)
            .limit(limit)
        )
        return [(r[0], int(r[1])) for r in (await self.session.execute(statement))]

    async def organizations(
        self, code: str, start: datetime, end: datetime, *, limit: int
    ) -> list[tuple[str, int]]:
        """Organizations the sources named in the country's events, most frequent first."""
        name = func.unnest(EventEnrichment.organizations).label("name")
        inner = self._in_country(code, start, end).add_columns(Event.id, name).subquery()
        statement = (
            select(inner.c.name, func.count(func.distinct(inner.c.id)))
            .group_by(inner.c.name)
            .order_by(func.count(func.distinct(inner.c.id)).desc(), inner.c.name)
            .limit(limit)
        )
        return [(r[0], int(r[1])) for r in (await self.session.execute(statement))]

    async def window_counts(
        self,
        code: str | None,
        *,
        end: datetime,
        window: timedelta,
        windows: int,
        record_sources: Subquery,
    ) -> list[tuple[str, str, str | None, int, int]]:
        """(country, category, origin source slug, window index, events) for the ``windows``
        consecutive windows of ``window`` ending at ``end``; index 0 is the latest. An event
        counts for every country it is placed in. Only ``code`` when given."""
        start = end - window * windows
        seconds = window.total_seconds()
        origin = aliased(EventSource)
        country = func.unnest(EventEnrichment.country_codes).label("country")
        index = func.floor(func.extract("epoch", literal(end) - Event.occurred_at) / seconds).label(
            "idx"
        )
        inner = (
            select(
                country,
                EventCategory.slug.label("category"),
                record_sources.c.source_slug.label("source"),
                index,
            )
            .select_from(Event)
            .join(EventEnrichment, EventEnrichment.event_id == Event.id)
            .join(EventCategory, EventCategory.id == Event.category_id)
            .outerjoin(
                origin, and_(origin.event_id == Event.id, origin.role == EventSourceRole.ORIGIN)
            )
            .outerjoin(record_sources, record_sources.c.record_id == origin.source_record_id)
            .where(
                Event.status != EventStatus.RETRACTED,
                Event.occurred_at >= start,
                Event.occurred_at < end,
            )
        )
        if code is not None:
            inner = inner.where(EventEnrichment.country_codes.contains([code]))
        sub = inner.subquery()
        statement = select(sub.c.country, sub.c.category, sub.c.source, sub.c.idx, func.count())
        if code is not None:
            statement = statement.where(sub.c.country == code)
        statement = statement.group_by(sub.c.country, sub.c.category, sub.c.source, sub.c.idx)
        return [
            (str(r[0]), str(r[1]), None if r[2] is None else str(r[2]), int(r[3]), int(r[4]))
            for r in (await self.session.execute(statement))
        ]

    async def severity_counts(
        self, code: str, start: datetime, end: datetime
    ) -> list[tuple[str, str, int]]:
        """(category, severity level, events) for the country's events."""
        statement = (
            self._in_country(code, start, end)
            .add_columns(EventCategory.slug, Event.severity_level, func.count(Event.id))
            .group_by(EventCategory.slug, Event.severity_level)
        )
        return [
            (str(r[0]), str(getattr(r[1], "value", r[1])), int(r[2]))
            for r in (await self.session.execute(statement))
        ]

    async def category_totals(self, start: datetime, end: datetime) -> dict[str, int]:
        """Events per top-level category anywhere (placed in a country or not)."""
        statement = (
            select(EventCategory.slug, func.count(Event.id))
            .join(Event, Event.category_id == EventCategory.id)
            .where(
                Event.status != EventStatus.RETRACTED,
                Event.occurred_at >= start,
                Event.occurred_at < end,
            )
            .group_by(EventCategory.slug)
        )
        return {str(r[0]): int(r[1]) for r in (await self.session.execute(statement))}

    async def first_occurrence_by_source(self, record_sources: Subquery) -> dict[str, datetime]:
        """Per origin source slug, the earliest occurrence time among its events."""
        origin = aliased(EventSource)
        statement = (
            select(record_sources.c.source_slug, func.min(Event.occurred_at))
            .select_from(Event)
            .join(origin, and_(origin.event_id == Event.id, origin.role == EventSourceRole.ORIGIN))
            .join(record_sources, record_sources.c.record_id == origin.source_record_id)
            .where(Event.status != EventStatus.RETRACTED)
            .group_by(record_sources.c.source_slug)
        )
        return {str(r[0]): r[1] for r in (await self.session.execute(statement))}

    async def categories_with_events(self) -> set[str]:
        """Top-level categories with at least one stored, non-retracted event anywhere."""
        statement = (
            select(EventCategory.slug)
            .join(Event, Event.category_id == EventCategory.id)
            .where(Event.status != EventStatus.RETRACTED)
            .distinct()
        )
        return set((await self.session.scalars(statement)).all())

    async def activity(
        self, start: datetime, end: datetime
    ) -> list[tuple[str, int, datetime, float | None, float | None]]:
        """Per primary country: events, latest last-seen and the mean of the events'
        primary points usable for proximity (None without such a point)."""
        primary = aliased(EventLocation)
        geometry = type_coerce(func.geometry(primary.location), Geometry)
        usable = EventEnrichment.usable_for_proximity.is_(True)
        lat = func.avg(func.ST_Y(geometry)).filter(usable)
        lon = func.avg(func.ST_X(geometry)).filter(usable)
        statement = (
            select(
                EventEnrichment.primary_country_code,
                func.count(Event.id),
                func.max(Event.last_seen_at),
                lat,
                lon,
            )
            .select_from(Event)
            .join(EventEnrichment, EventEnrichment.event_id == Event.id)
            .outerjoin(primary, and_(primary.event_id == Event.id, primary.is_primary))
            .where(
                EventEnrichment.primary_country_code.is_not(None),
                Event.status != EventStatus.RETRACTED,
                Event.occurred_at >= start,
                Event.occurred_at < end,
            )
            .group_by(EventEnrichment.primary_country_code)
            .order_by(EventEnrichment.primary_country_code)
        )
        return [
            (
                str(r[0]),
                int(r[1]),
                r[2],
                None if r[3] is None else float(r[3]),
                None if r[4] is None else float(r[4]),
            )
            for r in (await self.session.execute(statement))
        ]
