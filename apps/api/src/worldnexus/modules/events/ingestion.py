"""The ingestion pipeline for event providers (ADR-0020).

One call, :func:`ingest_provider`, runs one provider once:

1. skip if the provider is disabled or not configured, or another process is
   already ingesting it (a Redis lock per provider);
2. refresh its ``sources_source`` row and open an ingestion run whose window
   starts where the last successful run ended;
3. ``collect`` the window (fetch, validate, normalize; ADR-0019);
4. store every raw record verbatim, de-duplicated by ``(source, external_id)``;
   unchanged records are skipped, rejected ones quarantined with reasons;
5. create the record's event, update it when the record changed, or retract
   it when the record no longer describes one; never more than one event per
   record (enforced by a unique index); an unchanged record moves its event's
   ``last_seen_at`` on;
6. enrich, deduplicate and group every created or updated event, recording
   each step in its processing history (ADR-0021, ``processing.py``);
7. close the run with its statistics.

A provider failure fails only that provider's run: it is recorded on the run
and returned, never raised, so other providers carry on. Each record is
written in its own savepoint, so one bad record cannot undo the others, and
enrichment runs in a further savepoint: if it fails, the event is still
stored and the failure is recorded in its history.
Nothing is ever written for data a provider did not return.
"""

import logging
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, Final

import httpx2
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from worldnexus.core.redis import create_redis_client
from worldnexus.core.settings import Settings
from worldnexus.db.engine import create_async_db_engine
from worldnexus.db.session import create_async_session_factory
from worldnexus.modules.events.models import EventStatus, ProcessingStepKind
from worldnexus.modules.events.processing import process_event, record_seen, record_step
from worldnexus.modules.events.schemas import CanonicalEvent
from worldnexus.modules.events.service import (
    UnresolvedReferencesError,
    find_event_by_origin,
    record_canonical_event,
    retract_event,
    update_canonical_event,
)
from worldnexus.modules.sources import (
    BaseProvider,
    FetchWindow,
    NormalizedRecord,
    ProviderError,
    ProviderRegistry,
    RateLimiter,
    RawRecord,
    RecordOutcome,
    RedisHealthStore,
    RedisRateLimitBackend,
    ResponseIssue,
    build_provider,
    finish_ingestion_run,
    get_provider_registry,
    previous_window_end,
    start_ingestion_run,
    store_raw_record,
    sync_source,
)

logger = logging.getLogger("worldnexus.ingestion")

EventProvider = type[BaseProvider[CanonicalEvent]] | type[BaseProvider[CanonicalEvent | None]]

LOCK_PREFIX: Final = "worldnexus:ingest:lock:"
# Longer than any run can take: provider timeouts and budget waits are bounded.
LOCK_TIMEOUT_SECONDS: Final = 30 * 60
_MAX_ERROR_LENGTH: Final = 1_000


@dataclass(slots=True)
class IngestionReport:
    """What one ingestion of one provider did. Also printed by the manual command."""

    provider: str
    status: str  # succeeded | partial | failed | skipped
    reason: str | None = None
    run_id: uuid.UUID | None = None
    window_start: datetime | None = None
    window_end: datetime | None = None
    records_fetched: int = 0
    records_created: int = 0
    records_updated: int = 0
    records_unchanged: int = 0
    records_quarantined: int = 0
    events_created: int = 0
    events_updated: int = 0
    events_retracted: int = 0
    events_enriched: int = 0
    events_grouped: int = 0  # joined or stayed in a group with another report
    enrichment_failed: int = 0
    duration_ms: int = 0
    issues: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        for key in ("run_id", "window_start", "window_end"):
            value = data[key]
            data[key] = value.isoformat() if isinstance(value, datetime) else value
            if isinstance(value, uuid.UUID):
                data[key] = str(value)
        return data

    @property
    def stats(self) -> dict[str, int]:
        return {
            "records_unchanged": self.records_unchanged,
            "events_created": self.events_created,
            "events_updated": self.events_updated,
            "events_retracted": self.events_retracted,
            "events_enriched": self.events_enriched,
            "events_grouped": self.events_grouped,
            "enrichment_failed": self.enrichment_failed,
            "duration_ms": self.duration_ms,
        }


async def ingest_provider(
    provider: EventProvider,
    *,
    settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
    redis: Redis,
    task_id: str | None = None,
    transport: httpx2.AsyncBaseTransport | None = None,
    now: Callable[[], datetime] | None = None,
) -> IngestionReport:
    """Ingest one provider once. Returns a report; provider failures are not raised."""
    slug = provider.metadata.slug
    clock = now or (lambda: datetime.now(UTC))
    started = time.perf_counter()
    instance = build_provider(
        provider,
        settings=settings,
        limiter=RateLimiter(RedisRateLimitBackend(redis)),
        health=RedisHealthStore(redis),
        transport=transport,
        now=clock,
    )
    async with instance:
        try:
            instance.ensure_ready()
        except ProviderError as exc:
            return IngestionReport(provider=slug, status="skipped", reason=exc.message)

        lock = redis.lock(LOCK_PREFIX + slug, timeout=LOCK_TIMEOUT_SECONDS, blocking=False)
        if not await lock.acquire():
            return IngestionReport(
                provider=slug, status="skipped", reason="another ingestion of it is running"
            )
        try:
            report = await _run(instance, session_factory, clock, task_id, started)
        finally:
            try:
                await lock.release()
            except RedisError:  # expired or Redis gone; the TTL cleans up
                logger.warning("ingestion lock not released", extra={"fields": {"provider": slug}})
    logger.info("ingestion finished", extra={"fields": report.as_dict()})
    return report


async def _run(
    provider: BaseProvider[Any],
    session_factory: async_sessionmaker[AsyncSession],
    clock: Callable[[], datetime],
    task_id: str | None,
    started: float,
) -> IngestionReport:
    slug = provider.slug
    async with session_factory() as session:
        source_id = await sync_source(session, type(provider), provider.config)
        window = FetchWindow(start=await previous_window_end(session, source_id), end=clock())
        run_id = await start_ingestion_run(session, source_id, window, task_id=task_id)
        await session.commit()

    report = IngestionReport(
        provider=slug,
        status="running",
        run_id=run_id,
        window_start=window.start,
        window_end=window.end,
    )
    error: str | None = None
    try:
        result = await provider.collect(window)
    except ProviderError as exc:
        error = f"{exc.code}: {exc.message}"
    except Exception as exc:  # a bug in provider code: record it, keep other providers going
        logger.exception("provider crashed", extra={"fields": {"provider": slug}})
        error = f"provider_bug: unexpected {type(exc).__name__}"

    async with session_factory() as session:
        if error is None:
            report.records_fetched = len(result.records)
            report.window_start = result.covered.start
            for item in result.normalized:
                await _store_normalized(
                    session, source_id, run_id, result.fetched_at, item, report, clock
                )
            for rejected in result.rejected:
                await _store_rejected(
                    session,
                    source_id,
                    run_id,
                    result.fetched_at,
                    rejected.record,
                    rejected.issues,
                    report,
                )
        report.duration_ms = round((time.perf_counter() - started) * 1000)
        report.status = await finish_ingestion_run(
            session,
            run_id,
            window_start=report.window_start,
            fetched=report.records_fetched,
            created=report.records_created,
            updated=report.records_updated,
            quarantined=report.records_quarantined,
            stats=report.stats,
            error_message=error[:_MAX_ERROR_LENGTH] if error else None,
        )
        await session.commit()
    if error:
        report.reason = error
    return report


async def _store_normalized(
    session: AsyncSession,
    source_id: uuid.UUID,
    run_id: uuid.UUID,
    fetched_at: datetime,
    item: NormalizedRecord[Any],
    report: IngestionReport,
    clock: Callable[[], datetime],
) -> None:
    record: RawRecord = item.record
    event: CanonicalEvent | None = item.item
    origin = f"{report.provider}/{record.external_id}"[:300]
    to_process: uuid.UUID | None = None
    try:
        async with session.begin_nested():
            stored = await store_raw_record(
                session, source_id=source_id, run_id=run_id, record=record, fetched_at=fetched_at
            )
            existing = await find_event_by_origin(session, stored.id)
            if stored.outcome is RecordOutcome.UNCHANGED:
                report.records_unchanged += 1
                if existing is not None and existing.status is not EventStatus.RETRACTED:
                    await record_seen(session, existing.id, fetched_at)
                return
            if event is None:
                if existing is not None and existing.status is not EventStatus.RETRACTED:
                    await retract_event(session, existing.id, at=fetched_at)
                    await record_step(
                        session,
                        existing.id,
                        ProcessingStepKind.RETRACTED,
                        f"retracted: {origin} no longer describes an event",
                        run_id=run_id,
                    )
                    report.events_retracted += 1
                    to_process = existing.id
            elif existing is None:
                created = await record_canonical_event(session, event)
                await record_step(
                    session,
                    created.id,
                    ProcessingStepKind.CREATED,
                    f"created from {origin}",
                    run_id=run_id,
                )
                await record_seen(session, created.id, fetched_at)
                report.events_created += 1
                to_process = created.id
            else:
                await update_canonical_event(session, existing.id, event)
                await record_step(
                    session,
                    existing.id,
                    ProcessingStepKind.UPDATED,
                    f"updated from a changed {origin}",
                    run_id=run_id,
                )
                await record_seen(session, existing.id, fetched_at)
                report.events_updated += 1
                to_process = existing.id
            _count(report, stored.outcome)
    except UnresolvedReferencesError as exc:
        issues = [
            ResponseIssue(
                field=missing.kind,
                code="unresolved_reference",
                message=f"{missing.value}: {missing.reason}"[:300],
            )
            for missing in exc.missing
        ]
        await _store_rejected(session, source_id, run_id, fetched_at, record, issues, report)
        return
    except SQLAlchemyError as exc:
        logger.warning(
            "record could not be stored",
            extra={"fields": {"provider": report.provider, "external_id": record.external_id}},
        )
        issue = ResponseIssue(field="<record>", code="storage_error", message=type(exc).__name__)
        await _store_rejected(session, source_id, run_id, fetched_at, record, [issue], report)
        return
    if to_process is not None:
        await _process(session, to_process, run_id, report, clock)


async def _process(
    session: AsyncSession,
    event_id: uuid.UUID,
    run_id: uuid.UUID,
    report: IngestionReport,
    clock: Callable[[], datetime],
) -> None:
    """Enrich and deduplicate a stored event. A failure here never undoes the event."""
    try:
        async with session.begin_nested():
            result = await process_event(session, event_id, now=clock(), run_id=run_id)
    except Exception as exc:  # enrichment must not lose the record; recorded below
        logger.exception(
            "event enrichment failed",
            extra={"fields": {"provider": report.provider, "event_id": str(event_id)}},
        )
        report.enrichment_failed += 1
        try:
            async with session.begin_nested():
                await record_step(
                    session,
                    event_id,
                    ProcessingStepKind.FAILED,
                    f"enrichment failed: {type(exc).__name__}",
                    run_id=run_id,
                )
        except SQLAlchemyError:
            logger.exception("processing failure could not be recorded")
        return
    report.events_enriched += 1
    if result.grouped:
        report.events_grouped += 1


async def _store_rejected(
    session: AsyncSession,
    source_id: uuid.UUID,
    run_id: uuid.UUID,
    fetched_at: datetime,
    record: RawRecord,
    issues: list[ResponseIssue],
    report: IngestionReport,
) -> None:
    try:
        async with session.begin_nested():
            await store_raw_record(
                session,
                source_id=source_id,
                run_id=run_id,
                record=record,
                fetched_at=fetched_at,
                issues=issues,
            )
    except SQLAlchemyError:
        logger.exception(
            "quarantined record could not be stored",
            extra={"fields": {"provider": report.provider, "external_id": record.external_id}},
        )
        return
    report.records_quarantined += 1
    if len(report.issues) < 20:
        first = issues[0] if issues else None
        detail = f"{first.field} {first.code}" if first else "rejected"
        report.issues.append(f"{record.external_id}: {detail}")


def _count(report: IngestionReport, outcome: RecordOutcome) -> None:
    if outcome is RecordOutcome.CREATED:
        report.records_created += 1
    elif outcome is RecordOutcome.UPDATED:
        report.records_updated += 1


# --- running from configuration (Celery tasks and the manual command) ------------------

_CONNECTOR_PACKAGE: Final = "worldnexus.modules.events.connectors."


def event_providers(registry: ProviderRegistry | None = None) -> list[EventProvider]:
    """Registered providers that feed canonical events (those in ``events/connectors``)."""
    providers = registry if registry is not None else get_provider_registry()
    return [p for p in providers if p.__module__.startswith(_CONNECTOR_PACKAGE)]


def event_provider(slug: str, registry: ProviderRegistry | None = None) -> EventProvider:
    """The event provider registered as ``slug``; raises ``LookupError`` if there is none."""
    for provider in event_providers(registry):
        if provider.metadata.slug == slug:
            return provider
    msg = f"no event provider is registered as {slug!r}"
    raise LookupError(msg)


async def run_ingestion(
    providers: Sequence[EventProvider],
    *,
    settings: Settings,
    task_id: str | None = None,
) -> list[IngestionReport]:
    """Ingest ``providers`` one after another with resources built from ``settings``.

    Each provider succeeds or fails on its own; one failing never stops the next.
    """
    engine = create_async_db_engine(settings)
    redis = create_redis_client(settings)
    session_factory = create_async_session_factory(engine)
    reports: list[IngestionReport] = []
    try:
        for provider in providers:
            reports.append(
                await ingest_provider(
                    provider,
                    settings=settings,
                    session_factory=session_factory,
                    redis=redis,
                    task_id=task_id,
                )
            )
    finally:
        await redis.aclose()
        await engine.dispose()
    return reports
