"""Analysis module services for the API: pipeline health, failed jobs and retries.

No HTTP types here (CLAUDE.md §3); routers translate.
"""

import base64
import binascii
import uuid
from datetime import UTC, datetime, timedelta
from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.core.errors import AppError
from worldnexus.core.settings import Settings
from worldnexus.modules.analysis.analyst import Answer, answer_question
from worldnexus.modules.analysis.correlation_service import correlation_graph
from worldnexus.modules.analysis.engine import (
    FEED_CURSOR,
    PIPELINE_VERSION,
    STAGES,
    configured_llm,
)
from worldnexus.modules.analysis.language import language_name
from worldnexus.modules.analysis.models import JobStatus, ProcessingJob
from worldnexus.modules.analysis.repository import (
    CursorRepository,
    JobRepository,
    StageRunRepository,
    TranslationRepository,
    VerificationRepository,
)
from worldnexus.modules.analysis.schemas import (
    ClaimHistoryOut,
    ClaimOut,
    EventCorrelationGraph,
    EventEvidence,
    EvidenceOut,
    JobDetail,
    JobOut,
    JobPage,
    OriginOut,
    PipelineHealth,
    RecordTextOut,
    RetryResult,
    StageHealth,
    StageRunOut,
    TranslationOut,
)
from worldnexus.modules.events import event_digests
from worldnexus.modules.sources import record_keys_for_ids, record_snapshots

STALLED_AFTER: Final = timedelta(minutes=30)
MAX_PAGE: Final = 200


class JobNotFoundError(AppError):
    status_code = 404
    title = "Job not found"
    code = "job_not_found"


class InvalidCursorError(AppError):
    status_code = 400
    title = "Invalid cursor"
    code = "invalid_cursor"


class JobNotRetryableError(AppError):
    status_code = 409
    title = "Job cannot be retried"
    code = "job_not_retryable"


async def pipeline_health(
    session: AsyncSession, settings: Settings, *, now: datetime | None = None
) -> PipelineHealth:
    moment = now or datetime.now(UTC)
    jobs = JobRepository(session)
    runs = StageRunRepository(session)
    counts = await jobs.counts_by_status()
    hour = await jobs.finished_since(moment - timedelta(hours=1))
    oldest = await jobs.oldest_due(moment)
    failures = await runs.failures_since(moment - timedelta(hours=24))
    durations = await runs.durations_since(moment - timedelta(hours=24))
    cursor = await CursorRepository(session).get(FEED_CURSOR)
    llm, llm_error = configured_llm(settings)
    if oldest is not None and moment - oldest > STALLED_AFTER:
        status = "stalled"
    elif hour.get("failed", 0) + hour.get("dead", 0) > 0 or (
        counts.get(JobStatus.DEAD.value, 0) > 0
    ):
        status = "degraded"
    elif not counts:
        status = "idle"
    else:
        status = "ok"
    return PipelineHealth(
        pipeline_version=PIPELINE_VERSION,
        status=status,
        jobs_by_status={s.value: counts.get(s.value, 0) for s in JobStatus},
        finished_last_hour=hour,
        oldest_due_job_created_at=oldest,
        last_succeeded_at=await jobs.last_finished(JobStatus.SUCCEEDED),
        stages=[
            StageHealth(
                stage=stage.name,
                version=stage.version,
                succeeded_last_24h=durations.get(stage.name, (0, 0.0))[0],
                mean_duration_ms_last_24h=round(durations[stage.name][1], 1)
                if stage.name in durations
                else None,
                failed_last_24h=failures.get(stage.name, 0),
            )
            for stage in STAGES
        ],
        feed_cursor=cursor[0] if cursor else None,
        llm_provider=llm.kind if llm else settings.analysis_llm_provider.value,
        llm_model=llm.model if llm else None,
        llm_configuration_error=llm_error,
        checked_at=moment,
    )


def _encode_cursor(job: ProcessingJob) -> str:
    raw = f"{job.updated_at.isoformat()}|{job.id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode_cursor(value: str) -> tuple[datetime, uuid.UUID]:
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
        at, job_id = raw.split("|", 1)
        moment = datetime.fromisoformat(at)
        if moment.tzinfo is None:
            raise ValueError
        return moment, uuid.UUID(job_id)
    except (ValueError, binascii.Error, UnicodeDecodeError) as exc:
        raise InvalidCursorError("The cursor is not one this API returned.") from exc


async def _job_outs(session: AsyncSession, jobs: list[ProcessingJob]) -> list[JobOut]:
    keys = await record_keys_for_ids(session, [job.source_record_id for job in jobs])
    return [
        JobOut(
            id=job.id,
            source_record_id=job.source_record_id,
            source="/".join(keys[job.source_record_id]) if job.source_record_id in keys else None,
            content_hash=job.content_hash,
            pipeline_version=job.pipeline_version,
            status=job.status,
            attempts=job.attempts,
            max_attempts=job.max_attempts,
            next_attempt_at=job.next_attempt_at,
            last_error=job.last_error,
            last_error_stage=job.last_error_stage,
            created_at=job.created_at,
            updated_at=job.updated_at,
            finished_at=job.finished_at,
        )
        for job in jobs
    ]


async def list_jobs(
    session: AsyncSession,
    *,
    statuses: list[JobStatus] | None,
    cursor: str | None,
    limit: int,
) -> JobPage:
    size = max(1, min(limit, MAX_PAGE))
    rows = list(
        await JobRepository(session).page(
            statuses=statuses,
            before=_decode_cursor(cursor) if cursor else None,
            limit=size + 1,
        )
    )
    more = len(rows) > size
    rows = rows[:size]
    return JobPage(
        items=await _job_outs(session, rows),
        next_cursor=_encode_cursor(rows[-1]) if more and rows else None,
    )


async def get_job(session: AsyncSession, job_id: uuid.UUID) -> JobDetail:
    job = await JobRepository(session).get(job_id)
    if job is None:
        raise JobNotFoundError(f"No processing job {job_id}.")
    out = (await _job_outs(session, [job]))[0]
    runs = await StageRunRepository(session).for_job(job_id)
    return JobDetail(
        **out.model_dump(),
        stage_runs=[
            StageRunOut(
                id=run.id,
                stage=run.stage,
                stage_version=run.stage_version,
                attempt=run.attempt,
                status=run.status,
                started_at=run.started_at,
                finished_at=run.finished_at,
                duration_ms=run.duration_ms,
                error_type=run.error_type,
                error_message=run.error_message,
                output=run.output,
            )
            for run in runs
        ],
    )


async def retry_job(session: AsyncSession, job_id: uuid.UUID, *, now: datetime) -> RetryResult:
    job = await JobRepository(session).get(job_id)
    if job is None:
        raise JobNotFoundError(f"No processing job {job_id}.")
    if job.status not in {JobStatus.FAILED, JobStatus.DEAD}:
        raise JobNotRetryableError(
            f"Only failed or dead jobs can be retried; this job is {job.status.value}."
        )
    requeued = await JobRepository(session).requeue([job_id], now=now)
    await session.commit()
    return RetryResult(requeued=requeued)


async def retry_dead_jobs(
    session: AsyncSession, *, now: datetime, limit: int = 1_000
) -> RetryResult:
    jobs = JobRepository(session)
    ids = await jobs.ids_with_status(JobStatus.DEAD, limit=limit)
    requeued = await jobs.requeue(ids, now=now)
    await session.commit()
    return RetryResult(requeued=requeued)


__all__ = [
    "InvalidCursorError",
    "JobNotFoundError",
    "JobNotRetryableError",
    "get_job",
    "list_jobs",
    "pipeline_health",
    "retry_dead_jobs",
    "retry_job",
]


async def ask_analyst(
    session: AsyncSession,
    settings: Settings,
    question: str,
    *,
    event_ids: list[uuid.UUID],
    now: datetime,
) -> Answer:
    """Answer one analyst question from stored passages and keep its audit record."""
    llm, _ = configured_llm(settings) if settings.analysis_llm_analyst else (None, None)
    answer = await answer_question(
        session, question, settings=settings, llm=llm, now=now, event_ids=event_ids
    )
    await session.commit()
    return answer


# --- evidence and verification (ADR-0027) ---------------------------------------------

HISTORY_LIMIT: Final = 20


class EventNotFoundError(AppError):
    status_code = 404
    title = "Event not found"
    code = "event_not_found"


async def event_evidence(session: AsyncSession, event_id: uuid.UUID) -> EventEvidence:
    """The event's current claims with their evidence, origins and history."""
    if not await event_digests(session, [event_id]):
        raise EventNotFoundError(f"No event {event_id}.")
    repo = VerificationRepository(session)
    claims = await repo.current_claims(event_id)
    history = await repo.history([c.id for c in claims])
    record_ids = {e.source_record_id for c in claims for e in c.evidence}
    snapshots = await record_snapshots(session, record_ids)
    origins: dict[str, OriginOut] = {}
    out: list[ClaimOut] = []
    for claim in claims:
        evidence: list[EvidenceOut] = []
        for row in sorted(claim.evidence, key=lambda e: (e.stance.value, str(e.source_record_id))):
            snap = snapshots.get(row.source_record_id)
            name = snap.source_name if snap else "Unknown source"
            evidence.append(
                EvidenceOut(
                    source_record_id=row.source_record_id,
                    source_name=name,
                    source_url=snap.source_url if snap else None,
                    source_type=snap.source_type if snap else "unknown",
                    stance=row.stance.value,
                    label=row.label.value if row.label else None,
                    excerpt=row.excerpt,
                    modality=row.modality,
                    published_at=row.published_at or (snap.published_at if snap else None),
                    retrieved_at=row.retrieved_at or (snap.fetched_at if snap else None),
                    origin_key=row.origin_key,
                    origin_note=row.origin_note,
                    quality=row.quality.value if row.quality else None,
                    quality_flags=list(row.quality_flags),
                )
            )
            if row.origin_key:
                origin = origins.setdefault(
                    row.origin_key,
                    OriginOut(
                        key=row.origin_key,
                        note=row.origin_note,
                        source_record_ids=[],
                        source_names=[],
                    ),
                )
                if row.source_record_id not in origin.source_record_ids:
                    origin.source_record_ids.append(row.source_record_id)
                if name not in origin.source_names:
                    origin.source_names.append(name)
        out.append(
            ClaimOut(
                id=claim.id,
                statement=claim.statement,
                basis=claim.basis.value,
                status=claim.status.value,
                confidence=float(claim.confidence) if claim.confidence is not None else None,
                confidence_rationale=claim.confidence_rationale,
                supporting_reports=claim.supporting_reports,
                contradicting_reports=claim.contradicting_reports,
                independent_supporting=claim.independent_supporting,
                independent_contradicting=claim.independent_contradicting,
                producer=claim.producer.value,
                model_name=claim.model_name,
                prompt_version=claim.prompt_version,
                assessed_at=claim.assessed_at,
                evidence=evidence,
                history=[
                    ClaimHistoryOut(
                        at=h.created_at,
                        status=h.status.value,
                        is_current=h.is_current,
                        confidence=float(h.confidence) if h.confidence is not None else None,
                        supporting_reports=h.supporting_reports,
                        contradicting_reports=h.contradicting_reports,
                        independent_supporting=h.independent_supporting,
                        independent_contradicting=h.independent_contradicting,
                        reason=h.reason,
                        verification_version=h.verification_version,
                    )
                    for h in history.get(claim.id, [])[:HISTORY_LIMIT]
                ],
            )
        )
    # Disputed claims first, then source-reported facts, then summaries.
    order = {"disputed": 0, "supported": 1, "unverified": 2, "refuted": 3}
    basis_order = {"source_reported": 0, "ai_inference": 1, "rule_derived": 2}
    out.sort(key=lambda c: (order.get(c.status, 9), basis_order.get(c.basis, 9)))
    assessed = [c.assessed_at for c in claims if c.assessed_at is not None]
    texts = await TranslationRepository(session).for_records(sorted(record_ids))
    return EventEvidence(
        event_id=event_id,
        claims=out,
        origins=sorted(origins.values(), key=lambda o: (-len(o.source_record_ids), o.key)),
        reports=len(record_ids),
        assessed_at=max(assessed) if assessed else None,
        records=[
            RecordTextOut(
                source_record_id=record_id,
                language=content.language,
                language_name=language_name(content.language),
                translations=[
                    TranslationOut(
                        source_language=t.source_language,
                        target_language=t.target_language,
                        text=t.translated_text,
                        method=t.method,
                        model_name=t.model_name,
                        prompt_version=t.prompt_version,
                        passed_checks=t.passed,
                        checks=dict(t.checks),
                        created_at=t.created_at,
                    )
                    for t in translations
                ],
            )
            for record_id, (content, translations) in sorted(texts.items())
        ],
    )


# --- event correlation (ADR-0028) -----------------------------------------------------


async def event_correlations(
    session: AsyncSession, event_id: uuid.UUID, *, depth: int, include_stale: bool
) -> EventCorrelationGraph:
    graph = await correlation_graph(
        session, event_id, now=datetime.now(UTC), depth=depth, include_stale=include_stale
    )
    if graph is None:
        raise EventNotFoundError(f"No event {event_id}.")
    return graph
