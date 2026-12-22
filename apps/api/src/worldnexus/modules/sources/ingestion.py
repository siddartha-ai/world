"""Ingestion bookkeeping owned by the sources module (ADR-0020).

The ingestion pipeline (in the module the data feeds, e.g. ``events``) calls
these functions to keep the source registry in step with provider metadata,
open and close ingestion runs, and store each raw record exactly as the
provider published it. Nothing here interprets a payload.

The caller owns the transaction: functions flush, never commit.
"""

import hashlib
import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.modules.sources.models import IngestionRun, RecordStatus, RunStatus, SourceKind
from worldnexus.modules.sources.providers.base import BaseProvider, FetchWindow, RawRecord
from worldnexus.modules.sources.providers.config import ProviderConfig
from worldnexus.modules.sources.providers.errors import ResponseIssue
from worldnexus.modules.sources.repository import (
    IngestionRunRepository,
    RecordUpsert,
    RunCounts,
    SourceRecordRepository,
    SourceRepository,
)


class RecordOutcome(StrEnum):
    """What storing one raw record did."""

    CREATED = "created"  # first time this external id was seen
    UPDATED = "updated"  # seen before; the payload or status changed
    UNCHANGED = "unchanged"  # seen before, same payload, stored as valid: nothing written


@dataclass(frozen=True, slots=True)
class StoredRecord:
    id: uuid.UUID
    outcome: RecordOutcome


@dataclass(frozen=True, slots=True)
class RunSummary:
    """An ingestion run as reported by the manual ingestion command."""

    id: uuid.UUID
    status: str
    started_at: datetime
    finished_at: datetime | None
    window_start: datetime | None
    window_end: datetime | None
    records_fetched: int
    records_created: int
    records_updated: int
    records_quarantined: int
    error_message: str | None
    stats: dict[str, Any]


def content_hash(payload: dict[str, Any] | list[Any]) -> str:
    """SHA-256 of the payload's canonical JSON form (sorted keys, no whitespace)."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def sync_source(
    session: AsyncSession, provider: type[BaseProvider[Any]], config: ProviderConfig
) -> uuid.UUID:
    """Create or refresh the provider's ``sources_source`` row from its metadata."""
    metadata = provider.metadata
    per_minute = [
        window.requests * 60 // window.period_seconds
        for window in config.rate_limits
        if window.period_seconds <= 60
    ]
    values: dict[str, Any] = {
        "slug": metadata.slug,
        "name": metadata.name,
        "kind": SourceKind(metadata.kind.value),
        "homepage_url": str(metadata.homepage_url),
        "license": metadata.attribution.license,
        "terms_url": str(metadata.terms_url),
        "attribution": metadata.attribution.text,
        "allowed_hosts": sorted(metadata.allowed_hosts),
        "poll_interval_seconds": config.poll_interval_seconds,
        "rate_limit_per_minute": max(1, min(per_minute)) if per_minute else None,
        "is_enabled": config.enabled,
        "source_type": metadata.source_type.value,
    }
    return await SourceRepository(session).upsert_by_slug(values)


async def previous_window_end(session: AsyncSession, source_id: uuid.UUID) -> datetime | None:
    """Where the last successful run's window ended, so the next one can continue from it."""
    return await IngestionRunRepository(session).last_completed_window_end(source_id)


async def start_ingestion_run(
    session: AsyncSession,
    source_id: uuid.UUID,
    window: FetchWindow,
    *,
    task_id: str | None = None,
) -> uuid.UUID:
    run = await IngestionRunRepository(session).start(
        source_id=source_id,
        task_id=task_id,
        window_start=window.start,
        window_end=window.end,
    )
    return run.id


async def finish_ingestion_run(
    session: AsyncSession,
    run_id: uuid.UUID,
    *,
    window_start: datetime | None = None,
    fetched: int,
    created: int,
    updated: int,
    quarantined: int,
    stats: dict[str, int],
    error_message: str | None = None,
) -> str:
    """Close a run: ``failed`` with an error, else ``partial`` if anything was quarantined.

    ``window_start`` replaces the requested start with where the source's answer began,
    which is later after a gap longer than the source reaches back."""
    runs = IngestionRunRepository(session)
    run = await runs.get(run_id)
    if run is None:
        msg = f"ingestion run {run_id} does not exist"
        raise LookupError(msg)
    if window_start is not None:
        run.window_start = window_start
    if error_message is not None:
        status = RunStatus.FAILED
    elif quarantined:
        status = RunStatus.PARTIAL
    else:
        status = RunStatus.SUCCEEDED
    await runs.finish(
        run,
        status=status,
        counts=RunCounts(
            fetched=fetched, created=created, updated=updated, quarantined=quarantined
        ),
        error_message=error_message,
        stats=stats,
    )
    return status.value


async def store_raw_record(
    session: AsyncSession,
    *,
    source_id: uuid.UUID,
    run_id: uuid.UUID,
    record: RawRecord,
    fetched_at: datetime,
    issues: Sequence[ResponseIssue] | None = None,
) -> StoredRecord:
    """Store one raw record verbatim, de-duplicated by ``(source, external_id)``.

    ``issues`` quarantines the record with those reasons. A record already
    stored as valid with the same content is left untouched (``UNCHANGED``).
    """
    records = SourceRecordRepository(session)
    digest = content_hash(record.payload)
    status = RecordStatus.QUARANTINED if issues else RecordStatus.VALID
    existing = await records.hash_and_status(source_id=source_id, external_id=record.external_id)
    if existing is not None:
        existing_id, existing_hash, existing_status = existing
        if existing_hash == digest and existing_status is status is RecordStatus.VALID:
            return StoredRecord(existing_id, RecordOutcome.UNCHANGED)
    stored, created = await records.upsert(
        RecordUpsert(
            source_id=source_id,
            external_id=record.external_id,
            fetched_at=fetched_at,
            content_hash=digest,
            payload=record.payload,
            source_url=str(record.source_url) if record.source_url else None,
            published_at=record.published_at,
            source_updated_at=record.source_updated_at,
            ingestion_run_id=run_id,
            status=status,
            validation_errors=[issue.model_dump() for issue in issues] if issues else None,
        )
    )
    return StoredRecord(stored.id, RecordOutcome.CREATED if created else RecordOutcome.UPDATED)


async def quarantine_record(
    session: AsyncSession, record_id: uuid.UUID, issues: Sequence[ResponseIssue]
) -> None:
    """Mark a stored record invalid, with the reasons (for example unresolved references)."""
    await SourceRecordRepository(session).quarantine(
        record_id, [issue.model_dump() for issue in issues]
    )


async def recent_runs(session: AsyncSession, slug: str, *, limit: int = 20) -> list[RunSummary]:
    source = await SourceRepository(session).get_by_slug(slug)
    if source is None:
        return []
    runs = await IngestionRunRepository(session).list_recent(source.id, limit=limit)
    return [_summary(run) for run in runs]


async def ingestion_run_counts(
    session: AsyncSession, *, since: datetime
) -> dict[tuple[str, str], int]:
    """Ingestion runs started since ``since``, as (provider slug, status) -> count."""
    return await IngestionRunRepository(session).counts_since(since)


def _summary(run: IngestionRun) -> RunSummary:
    return RunSummary(
        id=run.id,
        status=run.status.value,
        started_at=run.started_at,
        finished_at=run.finished_at,
        window_start=run.window_start,
        window_end=run.window_end,
        records_fetched=run.records_fetched,
        records_created=run.records_created,
        records_updated=run.records_updated,
        records_quarantined=run.records_quarantined,
        error_message=run.error_message,
        stats=dict(run.stats),
    )


@dataclass(frozen=True, slots=True)
class SourceCoverage:
    """When a source was polled for data inside a period (ADR-0033): the merged fetch
    windows of its finished runs. Runs that recorded no window start (every source's first
    run, before providers reported how far back they reach) leave coverage unknown up to
    ``unknown_until``; later runs state theirs."""

    slug: str
    name: str
    windows: list[tuple[datetime, datetime]]
    unknown_until: datetime | None = None

    @property
    def windowless(self) -> bool:
        """Some runs recorded no window."""
        return self.unknown_until is not None

    def unknown_at(self, moment: datetime) -> bool:
        """Whether coverage at ``moment`` cannot be stated."""
        return self.unknown_until is not None and moment < self.unknown_until


def _merge(windows: Sequence[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    merged: list[tuple[datetime, datetime]] = []
    for start, end in sorted(windows):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


async def ingestion_coverage(
    session: AsyncSession, start: datetime, end: datetime
) -> list[SourceCoverage]:
    """Per source, the parts of [start, end) its finished ingestion runs asked it for.
    Sources with neither windows in the period nor windowless runs are left out."""
    runs = IngestionRunRepository(session)
    windows: dict[uuid.UUID, list[tuple[datetime, datetime]]] = {}
    for source_id, window_start, window_end in await runs.finished_windows(start, end):
        windows.setdefault(source_id, []).append((max(window_start, start), min(window_end, end)))
    unknown = await runs.unwindowed_until()
    ids = sorted(set(windows) | set(unknown))
    sources = {s.id: s for s in await SourceRepository(session).list_by_ids(ids)} if ids else {}
    return sorted(
        (
            SourceCoverage(
                slug=source.slug,
                name=source.name,
                windows=_merge(windows.get(source_id, [])),
                unknown_until=unknown.get(source_id),
            )
            for source_id in ids
            if (source := sources.get(source_id)) is not None
        ),
        key=lambda c: c.slug,
    )
