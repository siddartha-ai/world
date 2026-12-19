"""Read-only queries behind ``events.digests``: compact views of events for other modules.

Private to the module. Only reads; never writes event data.
"""

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import and_, func, or_, select, type_coerce
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from worldnexus.modules.events.models import (
    DedupDecision,
    Event,
    EventCategory,
    EventCluster,
    EventClusterMember,
    EventEnrichment,
    EventLocation,
    EventSource,
    EventStatus,
)
from worldnexus.modules.events.repository import _point


class DigestRepository:
    """Batch reads of events with their category, primary point, enrichment and cluster."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _base(self) -> Any:  # Any: a Select of a heterogeneous row of columns and entities
        primary = aliased(EventLocation)
        subcategory = aliased(EventCategory)
        geometry = type_coerce(func.geometry(primary.location), Geometry)
        return (
            select(
                Event,
                EventCategory.slug,
                subcategory.slug,
                func.ST_Y(geometry),
                func.ST_X(geometry),
                primary.precision,
                primary.place_name,
                EventEnrichment,
                EventClusterMember.cluster_id,
                EventCluster.report_count,
            )
            .join(EventCategory, EventCategory.id == Event.category_id)
            .outerjoin(subcategory, subcategory.id == Event.subcategory_id)
            .outerjoin(primary, and_(primary.event_id == Event.id, primary.is_primary))
            .outerjoin(EventEnrichment, EventEnrichment.event_id == Event.id)
            .outerjoin(EventClusterMember, EventClusterMember.event_id == Event.id)
            .outerjoin(EventCluster, EventCluster.id == EventClusterMember.cluster_id)
        )

    async def rows_for_events(self, event_ids: Sequence[uuid.UUID]) -> list[tuple[Any, ...]]:
        """(event, category, subcategory, lat, lon, precision, place, enrichment, cluster id,
        cluster report count) per event. Any: a heterogeneous row."""
        if not event_ids:
            return []
        statement = self._base().where(Event.id.in_(list(event_ids))).order_by(Event.id)
        return [tuple(row) for row in (await self.session.execute(statement)).all()]

    async def source_record_ids(
        self, event_ids: Sequence[uuid.UUID]
    ) -> dict[uuid.UUID, list[uuid.UUID]]:
        if not event_ids:
            return {}
        statement = (
            select(EventSource.event_id, EventSource.source_record_id)
            .where(EventSource.event_id.in_(list(event_ids)))
            .order_by(EventSource.created_at, EventSource.source_record_id)
        )
        result: dict[uuid.UUID, list[uuid.UUID]] = {}
        for event_id, record_id in (await self.session.execute(statement)).all():
            result.setdefault(event_id, []).append(record_id)
        return result

    async def events_for_records(
        self, record_ids: Sequence[uuid.UUID]
    ) -> dict[uuid.UUID, list[uuid.UUID]]:
        """Source record id -> ids of the events it is linked to."""
        if not record_ids:
            return {}
        statement = (
            select(EventSource.source_record_id, EventSource.event_id)
            .where(EventSource.source_record_id.in_(list(record_ids)))
            .order_by(EventSource.source_record_id, EventSource.event_id)
        )
        result: dict[uuid.UUID, list[uuid.UUID]] = {}
        for record_id, event_id in (await self.session.execute(statement)).all():
            result.setdefault(record_id, []).append(event_id)
        return result

    async def cluster_decisions(self, event_id: uuid.UUID) -> list[tuple[Any, ...]]:
        """The latest dedup decision between ``event_id`` and every other member of its
        cluster, in either direction, plus decisions about reports outside it."""
        statement = (
            select(
                DedupDecision.event_id,
                DedupDecision.candidate_event_id,
                DedupDecision.outcome,
                DedupDecision.rule,
                DedupDecision.score,
                DedupDecision.rationale,
                DedupDecision.engine_version,
                DedupDecision.created_at,
            )
            .where(
                or_(
                    DedupDecision.event_id == event_id,
                    DedupDecision.candidate_event_id == event_id,
                )
            )
            .order_by(DedupDecision.created_at.desc(), DedupDecision.id.desc())
        )
        return [tuple(row) for row in (await self.session.execute(statement)).all()]

    async def cluster_member_ids(self, event_id: uuid.UUID) -> list[uuid.UUID]:
        mine = (
            select(EventClusterMember.cluster_id)
            .where(EventClusterMember.event_id == event_id)
            .scalar_subquery()
        )
        statement = (
            select(EventClusterMember.event_id)
            .where(EventClusterMember.cluster_id == mine, EventClusterMember.event_id != event_id)
            .order_by(EventClusterMember.event_id)
        )
        return list((await self.session.scalars(statement)).all())

    async def nearby_event_ids(
        self,
        *,
        event_id: uuid.UUID,
        lat: float,
        lon: float,
        radius_m: float,
        start: datetime,
        end: datetime,
        limit: int,
    ) -> list[uuid.UUID]:
        """Non-retracted events (any category) with a primary point within ``radius_m``."""
        primary = aliased(EventLocation)
        statement = (
            select(Event.id)
            .join(primary, and_(primary.event_id == Event.id, primary.is_primary))
            .where(
                Event.id != event_id,
                Event.status != EventStatus.RETRACTED,
                Event.occurred_at.between(start, end),
                func.ST_DWithin(primary.location, _point(lat=lat, lon=lon), radius_m),
            )
            .order_by(Event.occurred_at.desc(), Event.id)
            .limit(limit)
        )
        return list((await self.session.scalars(statement)).all())

    async def event_ids_sharing_actors(
        self,
        *,
        event_id: uuid.UUID,
        actors: Sequence[str],
        start: datetime,
        end: datetime,
        limit: int,
    ) -> list[uuid.UUID]:
        """Non-retracted enriched events naming any of ``actors`` (organizations or persons)."""
        if not actors:
            return []
        names = list(actors)
        statement = (
            select(Event.id)
            .join(EventEnrichment, EventEnrichment.event_id == Event.id)
            .where(
                Event.id != event_id,
                Event.status != EventStatus.RETRACTED,
                Event.occurred_at.between(start, end),
                or_(
                    EventEnrichment.organizations.overlap(names),
                    EventEnrichment.persons.overlap(names),
                ),
            )
            .order_by(Event.occurred_at.desc(), Event.id)
            .limit(limit)
        )
        return list((await self.session.scalars(statement)).all())

    async def event_ids_in_categories(
        self,
        *,
        event_id: uuid.UUID,
        categories: Sequence[str],
        countries: Sequence[str] | None,
        start: datetime,
        end: datetime,
        limit: int,
    ) -> list[uuid.UUID]:
        """Non-retracted events in any of the top-level ``categories`` (slugs), optionally
        only those whose enrichment names any of ``countries``."""
        if not categories:
            return []
        statement = (
            select(Event.id)
            .join(EventCategory, EventCategory.id == Event.category_id)
            .where(
                Event.id != event_id,
                Event.status != EventStatus.RETRACTED,
                Event.occurred_at.between(start, end),
                EventCategory.slug.in_(list(categories)),
            )
        )
        if countries is not None:
            if not countries:
                return []
            statement = statement.join(EventEnrichment, EventEnrichment.event_id == Event.id).where(
                EventEnrichment.country_codes.overlap(list(countries))
            )
        statement = statement.order_by(Event.occurred_at.desc(), Event.id).limit(limit)
        return list((await self.session.scalars(statement)).all())
