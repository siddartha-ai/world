"""The intelligence processing engine: runs the stages over source records (ADR-0024).

::

    source records (change feed) ─▶ enqueue jobs (one per record version, unique)
    claim due jobs (FOR UPDATE SKIP LOCKED) ─▶ for each job, each stage in order:
        extraction ▶ normalization ▶ interpretation ▶ classification ▶ entities
        ▶ deduplication ▶ relationships ▶ evidence ▶ summaries ▶ verification
        ▶ correlation

- Each stage runs in its own transaction and its result is stored in
  ``analysis_stage_run``; on retry, stages that already succeeded with the
  same version are reused, not run again.
- A failing stage is recorded with its error; the job is retried with
  exponential backoff until ``max_attempts``, then parked as ``dead`` until an
  operator retries it (admin API or ``python -m worldnexus.analyze retry``).
- A job whose record changed before it ran is ``superseded``: the newer
  version has its own job. Source records are only read, never written.
"""

import json
import logging
import time
import traceback
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from worldnexus.core.settings import Settings
from worldnexus.db.engine import create_async_db_engine
from worldnexus.db.session import create_async_session_factory
from worldnexus.modules.analysis.llm import LLMConfigurationError, LLMProvider, build_llm_provider
from worldnexus.modules.analysis.models import JobStatus, ProcessingJob, StageRun, StageStatus
from worldnexus.modules.analysis.repository import (
    CursorRepository,
    JobKey,
    JobRepository,
    StageRunRepository,
)
from worldnexus.modules.analysis.stages.base import (
    Stage,
    StageContext,
    StageOutput,
    StageSkipped,
)
from worldnexus.modules.analysis.stages.classification import ClassificationStage
from worldnexus.modules.analysis.stages.correlation import CorrelationStage
from worldnexus.modules.analysis.stages.deduplication import DeduplicationStage
from worldnexus.modules.analysis.stages.entities import EntityStage
from worldnexus.modules.analysis.stages.evidence import EvidenceStage
from worldnexus.modules.analysis.stages.extraction import ExtractionStage
from worldnexus.modules.analysis.stages.interpretation import InterpretationStage
from worldnexus.modules.analysis.stages.normalization import NormalizationStage
from worldnexus.modules.analysis.stages.relationships import RelationshipStage
from worldnexus.modules.analysis.stages.summaries import SummaryStage
from worldnexus.modules.analysis.stages.translation import TranslationStage
from worldnexus.modules.analysis.stages.verification import VerificationStage
from worldnexus.modules.events import event_digests_for_records
from worldnexus.modules.sources import record_snapshots, record_versions_changed_since

logger = logging.getLogger(__name__)

STAGES: Final[tuple[Stage, ...]] = (
    ExtractionStage(),
    NormalizationStage(),
    TranslationStage(),
    InterpretationStage(),
    ClassificationStage(),
    EntityStage(),
    DeduplicationStage(),
    RelationshipStage(),
    EvidenceStage(),
    SummaryStage(),
    VerificationStage(),
    CorrelationStage(),
)
STAGE_NAMES: Final = tuple(stage.name for stage in STAGES)
PIPELINE_VERSION: Final = "p1-" + "-".join(stage.version for stage in STAGES)
FEED_CURSOR: Final = "source-records"
# Re-read this much of the change feed behind the cursor: transactions that commit
# out of order can make a record appear behind a position already read.
FEED_OVERLAP: Final = timedelta(minutes=10)
FEED_MAX_PAGES: Final = 20
STALE_LOCK: Final = timedelta(minutes=30)
BACKOFF_BASE: Final = timedelta(minutes=1)
BACKOFF_MAX: Final = timedelta(hours=6)
MAX_ERROR_CHARS: Final = 4_000
MAX_OUTPUT_BYTES: Final = 512 * 1024

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)


def backoff(attempts: int) -> timedelta:
    """Delay before the next attempt after ``attempts`` failures: 1, 2, 4... minutes, capped."""
    return min(BACKOFF_BASE * 2 ** max(attempts - 1, 0), BACKOFF_MAX)


async def enqueue_changed_records(
    session: AsyncSession,
    *,
    settings: Settings,
    page_size: int = 1_000,
    now: datetime | None = None,
) -> int:
    """Create a pending job for every record version not yet processed by this pipeline
    version, reading the change feed from the stored cursor (minus ``FEED_OVERLAP``).
    The caller commits."""
    cursors = CursorRepository(session)
    jobs = JobRepository(session)
    cursor = await cursors.get(FEED_CURSOR)
    position = (cursor[0] - FEED_OVERLAP, uuid.UUID(int=0)) if cursor else None
    created = 0
    last = cursor
    for _ in range(FEED_MAX_PAGES):
        page = await record_versions_changed_since(session, position, limit=page_size)
        if not page:
            break
        created += await jobs.enqueue(
            [JobKey(v.id, v.content_hash) for v in page],
            pipeline_version=PIPELINE_VERSION,
            max_attempts=settings.analysis_pipeline_max_attempts,
            now=now or utc_now(),
        )
        position = page[-1].feed_position
        if last is None or position > last:
            last = position
        if len(page) < page_size:
            break
    if last is not None and last != cursor:
        await cursors.set(FEED_CURSOR, last)
    return created


async def enqueue_all_records(
    session: AsyncSession, *, settings: Settings, now: datetime | None = None
) -> int:
    """Backfill: enqueue every valid record version (e.g. after a pipeline version change)."""
    jobs = JobRepository(session)
    position: tuple[datetime, uuid.UUID] | None = None
    created = 0
    while True:
        page = await record_versions_changed_since(session, position, limit=1_000)
        if not page:
            return created
        created += await jobs.enqueue(
            [JobKey(v.id, v.content_hash) for v in page],
            pipeline_version=PIPELINE_VERSION,
            max_attempts=settings.analysis_pipeline_max_attempts,
            now=now or utc_now(),
        )
        position = page[-1].feed_position


@dataclass(frozen=True, slots=True)
class JobOutcome:
    job_id: uuid.UUID
    status: JobStatus
    stages: dict[str, str]  # stage -> succeeded | skipped | reused | failed
    error: str | None = None


def _dump(output: StageOutput) -> dict[str, Any]:  # Any: JSON
    data = output.model_dump(mode="json")
    return {"kind": type(output).__name__, "data": data}


def _load(stage: Stage, run: StageRun) -> StageOutput:
    payload = run.output or {}
    data = payload.get("data", {})
    if run.status is StageStatus.SKIPPED:
        return StageSkipped.model_validate(data)
    return stage.output_model.model_validate(data)


def _bounded(output: dict[str, Any]) -> dict[str, Any]:  # Any: JSON
    """Very large outputs are stored as a marker; the stage's own tables keep the data."""
    size = len(json.dumps(output, separators=(",", ":")))
    if size <= MAX_OUTPUT_BYTES:
        return output
    return {"kind": output.get("kind"), "truncated": True, "bytes": size}


async def process_job(
    sessions: async_sessionmaker[AsyncSession],
    job_id: uuid.UUID,
    *,
    settings: Settings,
    llm: LLMProvider | None,
    clock: Clock = utc_now,
    stages: tuple[Stage, ...] = STAGES,
) -> JobOutcome:
    """Run every stage of one claimed job. Never raises for a stage failure: the failure
    is recorded on the job and its stage run."""
    async with sessions() as session:
        job = await session.get(ProcessingJob, job_id)
        if job is None:
            msg = f"processing job {job_id} does not exist"
            raise LookupError(msg)
        record = (await record_snapshots(session, [job.source_record_id])).get(job.source_record_id)
        if record is None or record.content_hash != job.content_hash or record.status != "valid":
            reason = (
                "the source record no longer exists"
                if record is None
                else "the source record is quarantined"
                if record.status != "valid"
                else "the source record changed before this job ran; a newer job processes it"
            )
            await JobRepository(session).finish(
                job_id, status=JobStatus.SUPERSEDED, now=clock(), error=reason
            )
            await session.commit()
            return JobOutcome(job_id, JobStatus.SUPERSEDED, {}, reason)
        digests = await event_digests_for_records(session, [record.id])
        events = tuple(digests.get(record.id, []))
        reusable = await StageRunRepository(session).latest_successes(job_id)
        attempt = job.attempts
        max_attempts = job.max_attempts
        await session.commit()

        outputs: dict[str, StageOutput] = {}
        report: dict[str, str] = {}
        for stage in stages:
            prior = reusable.get(stage.name)
            if prior is not None and prior.stage_version == stage.version and prior.output:
                try:
                    outputs[stage.name] = _load(stage, prior)
                    report[stage.name] = "reused"
                    continue
                except ValueError:
                    pass  # an unreadable (e.g. truncated) output: run the stage again
            started = clock()
            t0 = time.monotonic()
            context = StageContext(
                session=session,
                job_id=job_id,
                record=record,
                events=events,
                outputs=dict(outputs),
                settings=settings,
                llm=llm,
                now=started,
            )
            try:
                result = await stage.run(context)
                duration = int((time.monotonic() - t0) * 1000)
                session.add(
                    StageRun(
                        job_id=job_id,
                        stage=stage.name,
                        stage_version=stage.version,
                        attempt=attempt,
                        status=StageStatus(result.status),
                        started_at=started,
                        finished_at=max(clock(), started),
                        duration_ms=duration,
                        output=_bounded(_dump(result.output)),
                    )
                )
                await session.commit()
            except Exception as exc:
                await session.rollback()
                duration = int((time.monotonic() - t0) * 1000)
                error = f"{type(exc).__name__}: {exc}"[:MAX_ERROR_CHARS]
                logger.warning(
                    "analysis stage failed",
                    extra={
                        "job_id": str(job_id),
                        "stage": stage.name,
                        "error_type": type(exc).__name__,
                    },
                )
                now = max(clock(), started)
                session.add(
                    StageRun(
                        job_id=job_id,
                        stage=stage.name,
                        stage_version=stage.version,
                        attempt=attempt,
                        status=StageStatus.FAILED,
                        started_at=started,
                        finished_at=now,
                        duration_ms=duration,
                        output=None,
                        error_type=type(exc).__name__[:200],
                        error_message=(
                            error + "\n" + "".join(traceback.format_exception(exc)[-3:])
                        )[:MAX_ERROR_CHARS],
                    )
                )
                dead = attempt >= max_attempts
                await JobRepository(session).finish(
                    job_id,
                    status=JobStatus.DEAD if dead else JobStatus.FAILED,
                    now=now,
                    error=error,
                    error_stage=stage.name,
                    next_attempt_at=None if dead else now + backoff(attempt),
                )
                await session.commit()
                report[stage.name] = "failed"
                return JobOutcome(
                    job_id, JobStatus.DEAD if dead else JobStatus.FAILED, report, error
                )
            outputs[stage.name] = result.output
            report[stage.name] = result.status
        await JobRepository(session).finish(job_id, status=JobStatus.SUCCEEDED, now=clock())
        await session.commit()
        return JobOutcome(job_id, JobStatus.SUCCEEDED, report)


@dataclass(slots=True)
class PipelineReport:
    enqueued: int = 0
    claimed: int = 0
    outcomes: Counter[str] = field(default_factory=Counter)
    llm: str = "none"
    llm_error: str | None = None
    failed_jobs: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "pipeline_version": PIPELINE_VERSION,
            "enqueued": self.enqueued,
            "claimed": self.claimed,
            "outcomes": dict(self.outcomes),
            "llm": self.llm,
            "llm_error": self.llm_error,
            "failed_jobs": self.failed_jobs[:20],
        }


def configured_llm(settings: Settings) -> tuple[LLMProvider | None, str | None]:
    """The configured model, or ``None`` and why (a misconfiguration is reported, and the
    pipeline carries on with rules only)."""
    try:
        return build_llm_provider(settings), None
    except LLMConfigurationError as exc:
        logger.error("language model misconfigured", extra={"error": str(exc)})
        return None, str(exc)


async def run_batch(
    sessions: async_sessionmaker[AsyncSession],
    *,
    settings: Settings,
    limit: int,
    worker: str,
    llm: LLMProvider | None,
    clock: Clock = utc_now,
    enqueue: bool = True,
    on_job: Callable[[JobOutcome], Awaitable[None]] | None = None,
) -> PipelineReport:
    """Enqueue new record versions, claim up to ``limit`` due jobs and process them."""
    report = PipelineReport(llm=f"{llm.kind}:{llm.model}" if llm else "none")
    if enqueue:
        async with sessions() as session:
            report.enqueued = await enqueue_changed_records(session, settings=settings, now=clock())
            await session.commit()
    async with sessions() as session:
        claimed = await JobRepository(session).claim(
            limit=limit, now=clock(), worker=worker, stale_after=STALE_LOCK
        )
        await session.commit()
    report.claimed = len(claimed)
    for job_id in claimed:
        outcome = await process_job(sessions, job_id, settings=settings, llm=llm, clock=clock)
        report.outcomes[outcome.status.value] += 1
        if outcome.status in {JobStatus.FAILED, JobStatus.DEAD}:
            report.failed_jobs.append(str(job_id))
        if on_job is not None:
            await on_job(outcome)
    return report


async def run_pipeline(
    *, settings: Settings, limit: int | None = None, worker: str = "cli"
) -> PipelineReport:
    """One pipeline batch with its own engine (Celery task and CLI entry point)."""
    engine = create_async_db_engine(settings)
    sessions = create_async_session_factory(engine)
    llm, llm_error = configured_llm(settings)
    try:
        report = await run_batch(
            sessions,
            settings=settings,
            limit=limit or settings.analysis_pipeline_batch_size,
            worker=worker,
            llm=llm,
        )
        report.llm_error = llm_error
        return report
    finally:
        await engine.dispose()


__all__ = [
    "PIPELINE_VERSION",
    "STAGES",
    "STAGE_NAMES",
    "JobOutcome",
    "PipelineReport",
    "backoff",
    "configured_llm",
    "enqueue_all_records",
    "enqueue_changed_records",
    "process_job",
    "run_batch",
    "run_pipeline",
]
