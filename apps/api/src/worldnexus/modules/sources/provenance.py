"""Provenance of stored source records, for other modules' read APIs (ADR-0010).

Other modules show where their data came from (source name, license,
attribution, the record's original URL) without importing this module's
models: they call these functions through ``worldnexus.modules.sources``.
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Select, Subquery, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only

from worldnexus.modules.sources.models import RecordStatus, Source, SourceRecord


@dataclass(frozen=True, slots=True)
class SourceSummary:
    """A source as shown next to its data: who published it and on what terms."""

    slug: str
    name: str
    license: str
    attribution: str
    homepage_url: str | None
    terms_url: str | None
    source_type: str = "unknown"  # primary | official | news | aggregator | unknown (ADR-0027)


@dataclass(frozen=True, slots=True)
class RecordProvenance:
    """One stored source record and the source that published it."""

    record_id: uuid.UUID
    external_id: str
    source_url: str | None
    published_at: datetime | None
    source_updated_at: datetime | None
    fetched_at: datetime
    source: SourceSummary


def _summary(source: Source) -> SourceSummary:
    return SourceSummary(
        slug=source.slug,
        name=source.name,
        license=source.license,
        attribution=source.attribution,
        homepage_url=source.homepage_url,
        terms_url=source.terms_url,
        source_type=source.source_type,
    )


class ProvenanceRepository:
    """Read-only queries over sources and their records (the module's SQL lives here)."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def for_records(
        self, record_ids: Sequence[uuid.UUID]
    ) -> list[tuple[SourceRecord, Source]]:
        if not record_ids:
            return []
        statement = (
            select(SourceRecord, Source)
            .join(Source, Source.id == SourceRecord.source_id)
            .where(SourceRecord.id.in_(record_ids))
            # Provenance never reads the raw payload, which can be large: leave it unloaded.
            .options(
                load_only(
                    SourceRecord.id,
                    SourceRecord.external_id,
                    SourceRecord.source_url,
                    SourceRecord.published_at,
                    SourceRecord.source_updated_at,
                    SourceRecord.fetched_at,
                    raiseload=True,
                )
            )
        )
        return [(row[0], row[1]) for row in await self.session.execute(statement)]

    @staticmethod
    def record_ids_from_sources(slugs: Sequence[str]) -> Select[uuid.UUID]:
        return (
            select(SourceRecord.id)
            .join(Source, Source.id == SourceRecord.source_id)
            .where(Source.slug.in_(slugs), SourceRecord.status == RecordStatus.VALID)
        )

    @staticmethod
    def record_sources() -> Subquery:
        return (
            select(SourceRecord.id.label("record_id"), Source.slug.label("source_slug"))
            .join(Source, Source.id == SourceRecord.source_id)
            .subquery("record_source")
        )

    async def sources(
        self, slugs: Sequence[str] | None = None, *, types: Sequence[str] | None = None
    ) -> Sequence[Source]:
        statement = select(Source).order_by(Source.name)
        if slugs is not None:
            statement = statement.where(Source.slug.in_(slugs))
        if types is not None:
            statement = statement.where(Source.source_type.in_(types))
        return (await self.session.scalars(statement)).all()


def record_ids_from_sources(slugs: Sequence[str]) -> Select[uuid.UUID]:
    """A subquery of valid record ids published by the sources ``slugs``.

    For ``IN`` filters in other modules' queries; it runs inside their statement.
    """
    return ProvenanceRepository.record_ids_from_sources(slugs)


def record_sources() -> Subquery:
    """A subquery of ``(record_id, source_slug)`` for every stored record.

    For grouping other modules' rows by source inside their own statement.
    """
    return ProvenanceRepository.record_sources()


async def record_provenance(
    session: AsyncSession, record_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, RecordProvenance]:
    """Provenance of each record; unknown ids are left out."""
    rows = await ProvenanceRepository(session).for_records(sorted(set(record_ids)))
    return {
        record.id: RecordProvenance(
            record_id=record.id,
            external_id=record.external_id,
            source_url=record.source_url,
            published_at=record.published_at,
            source_updated_at=record.source_updated_at,
            fetched_at=record.fetched_at,
            source=_summary(source),
        )
        for record, source in rows
    }


async def source_summaries(
    session: AsyncSession, slugs: Sequence[str] | None = None
) -> list[SourceSummary]:
    """Registered sources (all, or those in ``slugs``), sorted by name."""
    return [_summary(s) for s in await ProvenanceRepository(session).sources(slugs)]


async def sources_of_types(session: AsyncSession, types: Sequence[str]) -> list[SourceSummary]:
    """Registered sources whose source type is one of ``types``, sorted by name."""
    return [_summary(s) for s in await ProvenanceRepository(session).sources(types=types)]
