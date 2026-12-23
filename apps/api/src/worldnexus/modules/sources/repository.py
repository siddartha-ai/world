"""Data access for the sources module. Private to the module."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, func, literal_column, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.db.repository import Repository
from worldnexus.modules.sources.models import (
    IngestionRun,
    RecordStatus,
    RunStatus,
    Source,
    SourceRecord,
)


class SourceRepository(Repository[Source]):
    model = Source

    async def get_by_slug(self, slug: str) -> Source | None:
        return await self.session.scalar(select(Source).where(Source.slug == slug))

    async def list_by_ids(self, ids: Sequence[uuid.UUID]) -> Sequence[Source]:
        return (await self.session.scalars(select(Source).where(Source.id.in_(ids)))).all()

    async def list_enabled(self) -> Sequence[Source]:
        statement = select(Source).where(Source.is_enabled.is_(True)).order_by(Source.slug)
        return (await self.session.scalars(statement)).all()

    async def upsert_by_slug(self, values: dict[str, Any]) -> uuid.UUID:
        """Insert the source or update it in place by ``slug``; returns its id."""
        insert_statement = insert(Source).values(values)
        statement = insert_statement.on_conflict_do_update(
            index_elements=[Source.slug],
            set_={k: insert_statement.excluded[k] for k in values if k != "slug"},
        ).returning(Source.id)
        source_id: uuid.UUID = (await self.session.execute(statement)).scalar_one()
        return source_id


@dataclass(frozen=True, slots=True)
class RunCounts:
    fetched: int = 0
    created: int = 0
    updated: int = 0
    quarantined: int = 0


class IngestionRunRepository(Repository[IngestionRun]):
    model = IngestionRun

    async def counts_since(self, since: datetime) -> dict[tuple[str, str], int]:
        """Runs started at or after ``since``: (source slug, status) -> count."""
        query = (
            select(Source.slug, IngestionRun.status, func.count())
            .join(Source, Source.id == IngestionRun.source_id)
            .where(IngestionRun.started_at >= since)
            .group_by(Source.slug, IngestionRun.status)
        )
        rows = await self.session.execute(query)
        return {(slug, status.value): int(count) for slug, status, count in rows}

    async def finished_windows(
        self, start: datetime, end: datetime
    ) -> Sequence[tuple[uuid.UUID, datetime, datetime]]:
        """(source id, window start, window end) of succeeded or partial runs whose fetch
        window overlaps [start, end), in window order."""
        query = (
            select(IngestionRun.source_id, IngestionRun.window_start, IngestionRun.window_end)
            .where(
                IngestionRun.status.in_((RunStatus.SUCCEEDED, RunStatus.PARTIAL)),
                IngestionRun.window_start.is_not(None),
                IngestionRun.window_end.is_not(None),
                IngestionRun.window_start < end,
                IngestionRun.window_end > start,
            )
            .order_by(IngestionRun.source_id, IngestionRun.window_start)
        )
        rows = await self.session.execute(query)
        return [(r[0], r[1], r[2]) for r in rows if r[1] is not None and r[2] is not None]

    async def unwindowed_until(self) -> dict[uuid.UUID, datetime]:
        """Sources with finished runs that recorded no window start -> when the last of those
        runs read the source. Runs with no window at all say they do not cover events
        (news headlines, ADR-0044) and are left out."""
        read_at = func.max(IngestionRun.window_end)
        query = (
            select(IngestionRun.source_id, read_at)
            .where(
                IngestionRun.status.in_((RunStatus.SUCCEEDED, RunStatus.PARTIAL)),
                IngestionRun.window_start.is_(None),
                IngestionRun.window_end.is_not(None),
            )
            .group_by(IngestionRun.source_id)
        )
        rows = await self.session.execute(query)
        return {row[0]: row[1] for row in rows if row[1] is not None}

    async def start(
        self,
        *,
        source_id: uuid.UUID,
        task_id: str | None = None,
        window_start: datetime | None = None,
        window_end: datetime | None = None,
    ) -> IngestionRun:
        run = IngestionRun(
            source_id=source_id,
            task_id=task_id,
            window_start=window_start,
            window_end=window_end,
        )
        return await self.add(run)

    async def finish(
        self,
        run: IngestionRun,
        *,
        status: RunStatus,
        counts: RunCounts,
        error_message: str | None = None,
        stats: dict[str, int] | None = None,
    ) -> IngestionRun:
        """Close a run. The database rejects inconsistent states (see the CHECKs)."""
        if status is RunStatus.RUNNING:
            msg = "finish() needs a terminal status"
            raise ValueError(msg)
        # Read the clock before changing the row, so an autoflush cannot write a
        # half-finished run that the CHECK constraints reject.
        finished_at = await self.session.scalar(select(func.now()))
        run.status = status
        run.finished_at = finished_at
        run.records_fetched = counts.fetched
        run.records_created = counts.created
        run.records_updated = counts.updated
        run.records_quarantined = counts.quarantined
        run.error_message = error_message
        run.stats = dict(stats or {})
        await self.session.flush()
        return run

    async def last_completed_window_end(self, source_id: uuid.UUID) -> datetime | None:
        """``window_end`` of the newest run that finished with data (succeeded or partial)."""
        statement = (
            select(IngestionRun.window_end)
            .where(
                IngestionRun.source_id == source_id,
                IngestionRun.status.in_([RunStatus.SUCCEEDED, RunStatus.PARTIAL]),
                IngestionRun.window_end.is_not(None),
            )
            .order_by(IngestionRun.started_at.desc())
            .limit(1)
        )
        return await self.session.scalar(statement)

    async def list_recent(self, source_id: uuid.UUID, *, limit: int = 20) -> Sequence[IngestionRun]:
        statement = (
            select(IngestionRun)
            .where(IngestionRun.source_id == source_id)
            .order_by(IngestionRun.started_at.desc())
            .limit(limit)
        )
        return (await self.session.scalars(statement)).all()

    async def latest_for_source(self, source_id: uuid.UUID) -> IngestionRun | None:
        statement = (
            select(IngestionRun)
            .where(IngestionRun.source_id == source_id)
            .order_by(IngestionRun.started_at.desc())
            .limit(1)
        )
        return await self.session.scalar(statement)


@dataclass(frozen=True, slots=True)
class RecordUpsert:
    """Everything a connector knows about one fetched item."""

    source_id: uuid.UUID
    external_id: str
    fetched_at: datetime
    content_hash: str
    # Any: raw provider JSON; its shape is source-specific.
    payload: dict[str, Any] | list[Any]
    source_url: str | None = None
    published_at: datetime | None = None
    source_updated_at: datetime | None = None
    ingestion_run_id: uuid.UUID | None = None
    status: RecordStatus = RecordStatus.VALID
    # Any: structured validation messages, e.g. {"field": ..., "message": ...}.
    validation_errors: list[dict[str, Any]] | None = None


class SourceRecordRepository(Repository[SourceRecord]):
    model = SourceRecord

    async def upsert(self, record: RecordUpsert) -> tuple[SourceRecord, bool]:
        """Insert or update by ``(source_id, external_id)``; idempotent for re-runs.

        Returns the stored row and whether it was newly created.
        """
        values = {
            "source_id": record.source_id,
            "external_id": record.external_id,
            "fetched_at": record.fetched_at,
            "content_hash": record.content_hash,
            "payload": record.payload,
            "source_url": record.source_url,
            "published_at": record.published_at,
            "source_updated_at": record.source_updated_at,
            "ingestion_run_id": record.ingestion_run_id,
            "status": record.status,
            "validation_errors": record.validation_errors,
        }
        insert_statement = insert(SourceRecord).values(values)
        keys = ("source_id", "external_id")
        updatable = {k: insert_statement.excluded[k] for k in values if k not in keys}
        statement = insert_statement.on_conflict_do_update(
            constraint="uq_sources_source_record_external_id", set_=updatable
        ).returning(SourceRecord.id, literal_column("(xmax = 0)", Boolean).label("inserted"))
        row = (await self.session.execute(statement)).one()
        record_id, inserted = row
        stored = await self.session.get(SourceRecord, record_id, populate_existing=True)
        if stored is None:  # pragma: no cover - the row was just written in this transaction
            msg = "upserted source record vanished"
            raise RuntimeError(msg)
        return stored, bool(inserted)

    async def hash_and_status(
        self, *, source_id: uuid.UUID, external_id: str
    ) -> tuple[uuid.UUID, str, RecordStatus] | None:
        """``(id, content_hash, status)`` of a stored record, without loading its payload."""
        statement = select(SourceRecord.id, SourceRecord.content_hash, SourceRecord.status).where(
            SourceRecord.source_id == source_id, SourceRecord.external_id == external_id
        )
        row = (await self.session.execute(statement)).one_or_none()
        return None if row is None else (row[0], row[1], row[2])

    async def quarantine(self, record_id: uuid.UUID, errors: list[dict[str, Any]]) -> None:
        record = await self.session.get(SourceRecord, record_id)
        if record is None:
            msg = f"source record {record_id} does not exist"
            raise LookupError(msg)
        record.status = RecordStatus.QUARANTINED
        record.validation_errors = errors
        await self.session.flush()

    async def get_by_external_id(
        self, *, source_id: uuid.UUID, external_id: str
    ) -> SourceRecord | None:
        statement = select(SourceRecord).where(
            SourceRecord.source_id == source_id, SourceRecord.external_id == external_id
        )
        return await self.session.scalar(statement)

    async def list_quarantined(
        self, source_id: uuid.UUID, *, limit: int = 100
    ) -> Sequence[SourceRecord]:
        statement = (
            select(SourceRecord)
            .where(
                SourceRecord.source_id == source_id,
                SourceRecord.status == RecordStatus.QUARANTINED,
            )
            .order_by(SourceRecord.fetched_at.desc())
            .limit(limit)
        )
        return (await self.session.scalars(statement)).all()


class RecordLookupRepository:
    """Batch lookups between record ids and their ``(source slug, external id)`` keys."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def valid_ids_by_key(
        self, keys: Sequence[tuple[str, str]]
    ) -> dict[tuple[str, str], uuid.UUID]:
        """Ids of the *valid* records among ``keys``; quarantined or unknown keys are absent."""
        if not keys:
            return {}
        statement = (
            select(Source.slug, SourceRecord.external_id, SourceRecord.id)
            .join(Source, Source.id == SourceRecord.source_id)
            .where(
                tuple_(Source.slug, SourceRecord.external_id).in_(list(keys)),
                SourceRecord.status == RecordStatus.VALID,
            )
        )
        rows = (await self.session.execute(statement)).all()
        return {(slug, external_id): record_id for slug, external_id, record_id in rows}

    async def keys_by_id(self, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, tuple[str, str]]:
        if not ids:
            return {}
        statement = (
            select(SourceRecord.id, Source.slug, SourceRecord.external_id)
            .join(Source, Source.id == SourceRecord.source_id)
            .where(SourceRecord.id.in_(list(ids)))
        )
        rows = (await self.session.execute(statement)).all()
        return {record_id: (slug, external_id) for record_id, slug, external_id in rows}


class RecordFeedRepository:
    """Valid records with their source, in ``(updated_at, id)`` order: the change feed."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _select(self) -> Any:  # Any: a Select of (SourceRecord, Source) rows
        return select(SourceRecord, Source).join(Source, Source.id == SourceRecord.source_id)

    async def versions_changed_since(
        self, after: tuple[datetime, uuid.UUID] | None, *, limit: int
    ) -> Sequence[tuple[uuid.UUID, str, datetime]]:
        """``(id, content_hash, updated_at)`` of valid records after ``after``; no payloads."""
        statement = select(
            SourceRecord.id, SourceRecord.content_hash, SourceRecord.updated_at
        ).where(SourceRecord.status == RecordStatus.VALID)
        if after is not None:
            statement = statement.where(
                tuple_(SourceRecord.updated_at, SourceRecord.id) > tuple_(*after)
            )
        statement = statement.order_by(SourceRecord.updated_at, SourceRecord.id).limit(limit)
        return [(row[0], row[1], row[2]) for row in (await self.session.execute(statement)).all()]

    async def by_ids(self, ids: Sequence[uuid.UUID]) -> Sequence[tuple[SourceRecord, Source]]:
        if not ids:
            return []
        statement = self._select().where(SourceRecord.id.in_(list(ids)))
        return [(row[0], row[1]) for row in (await self.session.execute(statement)).all()]
