"""Data access for the analysis module. Private to the module."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, and_, delete, func, or_, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from worldnexus.db.repository import Repository
from worldnexus.modules.analysis.models import (
    AnalystAnswer,
    Claim,
    ClaimBasis,
    ClaimEvidence,
    ClaimHistory,
    Classification,
    EventCorrelation,
    EventLink,
    EventSummary,
    EvidencePassage,
    EvidenceStance,
    ExtractedEntity,
    ExtractionRun,
    JobStatus,
    PipelineCursor,
    ProcessingJob,
    Producer,
    RecordContent,
    RecordTranslation,
    StageRun,
    StageStatus,
    Statement,
)


class EventSummaryRepository(Repository[EventSummary]):
    model = EventSummary

    async def add_current(self, summary: EventSummary) -> EventSummary:
        """Store ``summary`` as the current one for its event and language.

        The previous current summary is kept (for audit) and marked not current
        in the same transaction, so the partial unique index never trips.
        """
        await self.session.execute(
            update(EventSummary)
            .where(
                EventSummary.event_id == summary.event_id,
                EventSummary.language == summary.language,
                EventSummary.is_current.is_(True),
            )
            .values(is_current=False)
            .execution_options(synchronize_session="fetch")
        )
        summary.is_current = True
        return await self.add(summary)

    async def current_for_event(self, event_id: uuid.UUID, language: str) -> EventSummary | None:
        statement = select(EventSummary).where(
            EventSummary.event_id == event_id,
            EventSummary.language == language,
            EventSummary.is_current.is_(True),
        )
        return await self.session.scalar(statement)

    async def current_for_events(
        self, event_ids: Sequence[uuid.UUID], language: str
    ) -> dict[uuid.UUID, EventSummary]:
        """The current summary of each given event that has one, by event id."""
        statement = select(EventSummary).where(
            EventSummary.event_id.in_(event_ids),
            EventSummary.language == language,
            EventSummary.is_current.is_(True),
        )
        return {s.event_id: s for s in await self.session.scalars(statement)}


class ClaimRepository(Repository[Claim]):
    model = Claim

    async def add_evidence(self, evidence: ClaimEvidence) -> ClaimEvidence:
        self.session.add(evidence)
        await self.session.flush()
        return evidence

    async def list_for_event(self, event_id: uuid.UUID) -> Sequence[Claim]:
        """Claims about an event with their evidence loaded."""
        statement = (
            select(Claim)
            .where(Claim.event_id == event_id)
            .options(selectinload(Claim.evidence))
            .order_by(Claim.created_at)
        )
        return (await self.session.scalars(statement)).all()


# --- intelligence processing pipeline (ADR-0024) --------------------------------------


@dataclass(frozen=True, slots=True)
class JobKey:
    source_record_id: uuid.UUID
    content_hash: str


class CursorRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, name: str) -> tuple[datetime, uuid.UUID] | None:
        row = await self.session.scalar(select(PipelineCursor).where(PipelineCursor.name == name))
        if row is None or row.position_at is None or row.position_id is None:
            return None
        return (row.position_at, row.position_id)

    async def set(self, name: str, position: tuple[datetime, uuid.UUID]) -> None:
        statement = pg_insert(PipelineCursor).values(
            name=name, position_at=position[0], position_id=position[1]
        )
        statement = statement.on_conflict_do_update(
            index_elements=[PipelineCursor.name],
            set_={
                "position_at": statement.excluded.position_at,
                "position_id": statement.excluded.position_id,
            },
        )
        await self.session.execute(statement)


class JobRepository(Repository[ProcessingJob]):
    model = ProcessingJob

    async def enqueue(
        self, keys: Sequence[JobKey], *, pipeline_version: str, max_attempts: int, now: datetime
    ) -> int:
        """Insert a pending job per key unless one exists for that content and version."""
        if not keys:
            return 0
        statement = (
            pg_insert(ProcessingJob)
            .values(
                [
                    {
                        "source_record_id": key.source_record_id,
                        "content_hash": key.content_hash,
                        "pipeline_version": pipeline_version,
                        "max_attempts": max_attempts,
                        "next_attempt_at": now,
                    }
                    for key in keys
                ]
            )
            .on_conflict_do_nothing(constraint="uq_analysis_processing_job_record_version")
            .returning(ProcessingJob.id)
        )
        return len((await self.session.execute(statement)).all())

    async def claim(
        self, *, limit: int, now: datetime, worker: str, stale_after: timedelta
    ) -> list[uuid.UUID]:
        """Lock up to ``limit`` due jobs for this worker (``FOR UPDATE SKIP LOCKED``).

        Due: pending or failed with ``next_attempt_at`` passed, or running but
        locked longer than ``stale_after`` (a worker that died mid-job).
        """
        due = (
            select(ProcessingJob.id)
            .where(
                or_(
                    and_(
                        ProcessingJob.status.in_([JobStatus.PENDING, JobStatus.FAILED]),
                        ProcessingJob.next_attempt_at <= now,
                    ),
                    and_(
                        ProcessingJob.status == JobStatus.RUNNING,
                        ProcessingJob.locked_at < now - stale_after,
                    ),
                )
            )
            .order_by(ProcessingJob.next_attempt_at, ProcessingJob.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        statement = (
            update(ProcessingJob)
            .where(ProcessingJob.id.in_(due.scalar_subquery()))
            .values(
                status=JobStatus.RUNNING,
                locked_at=now,
                locked_by=worker[:200],
                attempts=ProcessingJob.attempts + 1,
                started_at=func.coalesce(ProcessingJob.started_at, now),
            )
            .returning(ProcessingJob.id)
            .execution_options(synchronize_session=False)
        )
        return sorted(row[0] for row in (await self.session.execute(statement)).all())

    async def finish(
        self,
        job_id: uuid.UUID,
        *,
        status: JobStatus,
        now: datetime,
        error: str | None = None,
        error_stage: str | None = None,
        next_attempt_at: datetime | None = None,
    ) -> None:
        values: dict[str, object] = {
            "status": status,
            "locked_at": None,
            "locked_by": None,
            "last_error": error,
            "last_error_stage": error_stage,
        }
        if status in {JobStatus.SUCCEEDED, JobStatus.DEAD, JobStatus.SUPERSEDED}:
            values["finished_at"] = now
        if next_attempt_at is not None:
            values["next_attempt_at"] = next_attempt_at
        await self.session.execute(
            update(ProcessingJob)
            .where(ProcessingJob.id == job_id)
            .values(**values)
            .execution_options(synchronize_session=False)
        )

    async def requeue(self, job_ids: Sequence[uuid.UUID], *, now: datetime) -> int:
        """Failed or dead jobs back to pending, due now. Attempts start again."""
        if not job_ids:
            return 0
        statement = (
            update(ProcessingJob)
            .where(
                ProcessingJob.id.in_(list(job_ids)),
                ProcessingJob.status.in_([JobStatus.FAILED, JobStatus.DEAD]),
            )
            .values(
                status=JobStatus.PENDING,
                attempts=0,
                next_attempt_at=now,
                finished_at=None,
            )
            .returning(ProcessingJob.id)
            .execution_options(synchronize_session=False)
        )
        return len((await self.session.execute(statement)).all())

    async def ids_with_status(self, status: JobStatus, *, limit: int) -> list[uuid.UUID]:
        statement = (
            select(ProcessingJob.id)
            .where(ProcessingJob.status == status)
            .order_by(ProcessingJob.updated_at, ProcessingJob.id)
            .limit(limit)
        )
        return list((await self.session.scalars(statement)).all())

    async def counts_by_status(self) -> dict[str, int]:
        statement = select(ProcessingJob.status, func.count()).group_by(ProcessingJob.status)
        return {row[0].value: row[1] for row in (await self.session.execute(statement)).all()}

    async def oldest_due(self, now: datetime) -> datetime | None:
        statement = select(func.min(ProcessingJob.created_at)).where(
            ProcessingJob.status == JobStatus.PENDING, ProcessingJob.next_attempt_at <= now
        )
        return await self.session.scalar(statement)

    async def finished_since(self, since: datetime) -> dict[str, int]:
        statement = (
            select(ProcessingJob.status, func.count())
            .where(ProcessingJob.finished_at >= since)
            .group_by(ProcessingJob.status)
        )
        return {row[0].value: row[1] for row in (await self.session.execute(statement)).all()}

    async def last_finished(self, status: JobStatus) -> datetime | None:
        return await self.session.scalar(
            select(func.max(ProcessingJob.finished_at)).where(ProcessingJob.status == status)
        )

    async def page(
        self,
        *,
        statuses: Sequence[JobStatus] | None,
        before: tuple[datetime, uuid.UUID] | None,
        limit: int,
    ) -> Sequence[ProcessingJob]:
        """Jobs newest change first, keyset-paginated on ``(updated_at, id)``."""
        statement = select(ProcessingJob)
        if statuses:
            statement = statement.where(ProcessingJob.status.in_(list(statuses)))
        if before is not None:
            statement = statement.where(
                tuple_(ProcessingJob.updated_at, ProcessingJob.id) < tuple_(*before)
            )
        statement = statement.order_by(
            ProcessingJob.updated_at.desc(), ProcessingJob.id.desc()
        ).limit(limit)
        return (await self.session.scalars(statement)).all()


class StageRunRepository(Repository[StageRun]):
    model = StageRun

    async def latest_successes(self, job_id: uuid.UUID) -> dict[str, StageRun]:
        """The latest succeeded or skipped run of each stage of ``job_id``."""
        statement = (
            select(StageRun)
            .where(
                StageRun.job_id == job_id,
                StageRun.status.in_([StageStatus.SUCCEEDED, StageStatus.SKIPPED]),
            )
            .order_by(StageRun.created_at, StageRun.id)
        )
        return {run.stage: run for run in (await self.session.scalars(statement)).all()}

    async def for_job(self, job_id: uuid.UUID) -> Sequence[StageRun]:
        statement = (
            select(StageRun)
            .where(StageRun.job_id == job_id)
            .order_by(StageRun.created_at, StageRun.id)
        )
        return (await self.session.scalars(statement)).all()

    async def failures_since(self, since: datetime) -> dict[str, int]:
        statement = (
            select(StageRun.stage, func.count())
            .where(StageRun.status == StageStatus.FAILED, StageRun.created_at >= since)
            .group_by(StageRun.stage)
        )
        return {row[0]: row[1] for row in (await self.session.execute(statement)).all()}

    async def durations_since(self, since: datetime) -> dict[str, tuple[int, float]]:
        """stage -> (runs, mean duration in ms) for successful runs since ``since``."""
        statement = (
            select(StageRun.stage, func.count(), func.avg(StageRun.duration_ms))
            .where(StageRun.status == StageStatus.SUCCEEDED, StageRun.created_at >= since)
            .group_by(StageRun.stage)
        )
        return {
            row[0]: (row[1], float(row[2] or 0))
            for row in (await self.session.execute(statement)).all()
        }


class TranslationRepository:
    """Machine translations of record content (ADR-0039). Originals are never touched."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def store(self, *, content_id: uuid.UUID, **values: Any) -> RecordTranslation:
        """Store (or replace, on a retry) the translation of ``content_id``."""
        await self.session.execute(
            delete(RecordTranslation).where(
                RecordTranslation.content_id == content_id,
                RecordTranslation.target_language == values["target_language"],
            )
        )
        row = RecordTranslation(content_id=content_id, **values)
        self.session.add(row)
        await self.session.flush()
        return row

    async def reusable(
        self, *, normalized_hash: str, target_language: str, prompt_version: str, model_name: str
    ) -> RecordTranslation | None:
        """A passed translation of exactly the same text by the same model and prompt,
        so a re-run of the pipeline does not pay for the same translation twice."""
        statement = (
            select(RecordTranslation)
            .join(RecordContent, RecordContent.id == RecordTranslation.content_id)
            .where(
                RecordContent.normalized_hash == normalized_hash,
                RecordTranslation.target_language == target_language,
                RecordTranslation.prompt_version == prompt_version,
                RecordTranslation.model_name == model_name,
                RecordTranslation.passed,
            )
            .order_by(RecordTranslation.created_at.desc())
            .limit(1)
        )
        return await self.session.scalar(statement)

    async def for_records(
        self, source_record_ids: Sequence[uuid.UUID]
    ) -> dict[uuid.UUID, tuple[RecordContent, list[RecordTranslation]]]:
        """The current content of each record with its translations."""
        if not source_record_ids:
            return {}
        contents = (
            await self.session.scalars(
                select(RecordContent).where(
                    RecordContent.source_record_id.in_(list(source_record_ids)),
                    RecordContent.is_current,
                )
            )
        ).all()
        found: dict[uuid.UUID, tuple[RecordContent, list[RecordTranslation]]] = {
            c.source_record_id: (c, []) for c in contents
        }
        by_content = {c.id: c.source_record_id for c in contents}
        if by_content:
            rows = await self.session.scalars(
                select(RecordTranslation)
                .where(RecordTranslation.content_id.in_(list(by_content)))
                .order_by(RecordTranslation.target_language)
            )
            for row in rows:
                found[by_content[row.content_id]][1].append(row)
        return found


class ContentRepository:
    """Record content and what was derived from it: classification and entities."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def store(
        self,
        *,
        job_id: uuid.UUID,
        source_record_id: uuid.UUID,
        content_hash: str,
        original_fields: list[dict[str, Any]],  # Any: JSON objects
        normalized_text: str,
        normalized_hash: str,
        language: str,
    ) -> RecordContent:
        """Store the content of ``job_id`` (replacing a partial earlier attempt's) as the
        record's current content; older contents of the record and their passages stop
        being current."""
        existing = await self.session.scalar(
            select(RecordContent).where(RecordContent.job_id == job_id)
        )
        if existing is not None:
            await self.session.delete(existing)
            await self.session.flush()
        await self.session.execute(
            update(RecordContent)
            .where(RecordContent.source_record_id == source_record_id, RecordContent.is_current)
            .values(is_current=False)
            .execution_options(synchronize_session=False)
        )
        await self.session.execute(
            update(EvidencePassage)
            .where(EvidencePassage.source_record_id == source_record_id, EvidencePassage.is_current)
            .values(is_current=False)
            .execution_options(synchronize_session=False)
        )
        content = RecordContent(
            job_id=job_id,
            source_record_id=source_record_id,
            content_hash=content_hash,
            original_fields=original_fields,
            normalized_text=normalized_text,
            normalized_hash=normalized_hash,
            language=language,
            is_current=True,
        )
        self.session.add(content)
        await self.session.flush()
        return content

    async def get(self, content_id: uuid.UUID) -> RecordContent | None:
        return await self.session.get(RecordContent, content_id)

    async def store_classification(self, *, content_id: str, **values: Any) -> None:
        statement = pg_insert(Classification).values(content_id=uuid.UUID(content_id), **values)
        statement = statement.on_conflict_do_update(
            index_elements=[Classification.content_id], set_=values
        )
        await self.session.execute(statement)

    async def replace_entities(self, content_id: str, rows: Sequence[dict[str, Any]]) -> None:
        key = uuid.UUID(content_id)
        await self.session.execute(delete(ExtractedEntity).where(ExtractedEntity.content_id == key))
        if rows:
            await self.session.execute(
                pg_insert(ExtractedEntity).values([{**row, "content_id": key} for row in rows])
            )

    async def records_with_text(
        self, normalized_hash: str, *, exclude_record: uuid.UUID, limit: int = 50
    ) -> list[uuid.UUID]:
        statement = (
            select(RecordContent.source_record_id)
            .where(
                RecordContent.normalized_hash == normalized_hash,
                RecordContent.is_current,
                RecordContent.source_record_id != exclude_record,
            )
            .order_by(RecordContent.source_record_id)
            .limit(limit)
        )
        return list((await self.session.scalars(statement)).all())


class PassageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def replace_for_content(self, content_id: str, rows: Sequence[dict[str, Any]]) -> None:
        key = uuid.UUID(content_id)
        await self.session.execute(delete(EvidencePassage).where(EvidencePassage.content_id == key))
        if rows:
            await self.session.execute(
                pg_insert(EvidencePassage).values([{**row, "content_id": key} for row in rows])
            )

    async def current_for_events(
        self, event_ids: Sequence[uuid.UUID], *, limit: int
    ) -> Sequence[EvidencePassage]:
        if not event_ids:
            return []
        statement = (
            select(EvidencePassage)
            .where(EvidencePassage.event_id.in_(list(event_ids)), EvidencePassage.is_current)
            .order_by(
                EvidencePassage.published_at.desc().nulls_last(),
                EvidencePassage.source_record_id,
                EvidencePassage.passage_index,
            )
            .limit(limit)
        )
        return (await self.session.scalars(statement)).all()

    async def search(
        self,
        *,
        terms: Sequence[str],
        countries: Sequence[str],
        category: str | None,
        since: datetime,
        until: datetime,
        limit: int,
    ) -> Sequence[EvidencePassage]:
        """Current passages in the time window, best full-text match first.

        Countries are a hard filter. Text terms (any of them) and the category
        widen each other: a passage qualifies by matching a term or the category.
        With neither, every passage in the window and countries qualifies.
        """
        when = func.coalesce(
            EvidencePassage.occurred_at, EvidencePassage.published_at, EvidencePassage.fetched_at
        )
        query = func.websearch_to_tsquery("english", " or ".join(terms)) if terms else None
        statement = select(EvidencePassage).where(
            EvidencePassage.is_current, when >= since, when <= until
        )
        if countries:
            statement = statement.where(EvidencePassage.country_codes.overlap(list(countries)))
        matches: list[ColumnElement[bool]] = []
        if query is not None:
            matches.append(EvidencePassage.search_vector.op("@@")(query))
        if category is not None:
            matches.append(EvidencePassage.category == category)
        if matches:
            statement = statement.where(or_(*matches))
        order = (
            [func.ts_rank(EvidencePassage.search_vector, query).desc()] if query is not None else []
        )
        statement = statement.order_by(
            *order,
            when.desc(),
            EvidencePassage.source_record_id,
            EvidencePassage.passage_index,
        ).limit(limit)
        return (await self.session.scalars(statement)).all()

    async def for_content(self, content_id: uuid.UUID) -> Sequence[EvidencePassage]:
        statement = (
            select(EvidencePassage)
            .where(EvidencePassage.content_id == content_id)
            .order_by(EvidencePassage.passage_index)
        )
        return (await self.session.scalars(statement)).all()


class LinkRepository(Repository[EventLink]):
    model = EventLink

    async def add_links(self, rows: Sequence[dict[str, Any]]) -> None:
        """Insert links; a link already found by the same rule version is kept as it is."""
        if not rows:
            return
        await self.session.execute(
            pg_insert(EventLink)
            .values(list(rows))
            .on_conflict_do_nothing(constraint="uq_analysis_event_link_pair")
        )

    async def for_event(self, event_id: uuid.UUID) -> Sequence[EventLink]:
        statement = (
            select(EventLink)
            .where(or_(EventLink.from_event_id == event_id, EventLink.to_event_id == event_id))
            .order_by(EventLink.score.desc(), EventLink.id)
        )
        return (await self.session.scalars(statement)).all()

    async def among(self, event_ids: Sequence[uuid.UUID]) -> Sequence[EventLink]:
        """Links whose two ends are both in ``event_ids``."""
        if len(event_ids) < 2:
            return []
        ids = list(event_ids)
        statement = (
            select(EventLink)
            .where(EventLink.from_event_id.in_(ids), EventLink.to_event_id.in_(ids))
            .order_by(EventLink.score.desc(), EventLink.id)
        )
        return (await self.session.scalars(statement)).all()


class AnalystAnswerRepository(Repository[AnalystAnswer]):
    model = AnalystAnswer


class SummaryRepository:
    """Summaries with one claim per sentence, each claim citing its source records."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def store(
        self,
        *,
        event_id: uuid.UUID,
        language: str,
        producer: Producer,
        model_provider: str | None,
        model_name: str,
        prompt_version: str,
        generated_at: datetime,
        sentences: Sequence[tuple[str, Sequence[tuple[uuid.UUID, str | None]]]],
    ) -> EventSummary:
        # The previous summary's claims stay for audit but are no longer current.
        await self.session.execute(
            update(Claim)
            .where(
                Claim.event_id == event_id,
                Claim.claim_key.is_(None),
                Claim.is_current.is_(True),
            )
            .values(is_current=False)
            .execution_options(synchronize_session="fetch")
        )
        summary = await EventSummaryRepository(self.session).add_current(
            EventSummary(
                event_id=event_id,
                language=language,
                summary_text=" ".join(text for text, _ in sentences)[:20000],
                producer=producer,
                model_provider=model_provider,
                model_name=model_name,
                prompt_version=prompt_version,
                generated_at=generated_at,
            )
        )
        for text, citations in sentences:
            claim = Claim(
                event_id=event_id,
                summary_id=summary.id,
                statement=text[:2000],
                producer=producer,
                basis=ClaimBasis.AI_INFERENCE
                if producer is Producer.AI
                else ClaimBasis.RULE_DERIVED,
                model_name=model_name,
                prompt_version=prompt_version,
            )
            self.session.add(claim)
            await self.session.flush()
            seen: set[uuid.UUID] = set()
            for record_id, excerpt in citations:
                if record_id in seen:
                    continue
                seen.add(record_id)
                self.session.add(
                    ClaimEvidence(
                        claim_id=claim.id,
                        source_record_id=record_id,
                        stance=EvidenceStance.SUPPORTS,
                        excerpt=excerpt[:2000] if excerpt and excerpt.strip() else None,
                    )
                )
        await self.session.flush()
        return summary


class ExtractionRepository(Repository[ExtractionRun]):
    """Extraction runs and their statements (ADR-0025). One run per content row."""

    model = ExtractionRun

    async def store(
        self,
        *,
        content_id: uuid.UUID,
        job_id: uuid.UUID,
        run: dict[str, Any],
        statements: Sequence[dict[str, Any]],
    ) -> uuid.UUID:
        """Replace the content's run (a retried stage writes it again) and its statements."""
        await self.session.execute(
            delete(ExtractionRun).where(ExtractionRun.content_id == content_id)
        )
        row = ExtractionRun(content_id=content_id, job_id=job_id, **run)
        self.session.add(row)
        await self.session.flush()
        if statements:
            await self.session.execute(
                pg_insert(Statement).values(
                    [{**s, "run_id": row.id, "position": i} for i, s in enumerate(statements)]
                )
            )
        return row.id

    async def for_content(self, content_id: uuid.UUID) -> ExtractionRun | None:
        return await self.session.scalar(
            select(ExtractionRun).where(ExtractionRun.content_id == content_id)
        )

    async def statements(self, run_id: uuid.UUID) -> list[Statement]:
        result = await self.session.scalars(
            select(Statement).where(Statement.run_id == run_id).order_by(Statement.position)
        )
        return list(result)


@dataclass(frozen=True, slots=True)
class RecordMaterial:
    text: str
    statements: tuple[tuple[str, str, str | None], ...]  # (statement, modality, attributed_to)


class VerificationRepository:
    """Claims, their evidence and provenance history (ADR-0027)."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_events(self, event_ids: Sequence[uuid.UUID]) -> None:
        """Serialize verification of the same events across concurrent jobs (sorted: no
        deadlocks). Held until the stage's transaction ends."""
        for event_id in sorted(set(event_ids)):
            await self.session.execute(
                select(func.pg_advisory_xact_lock(func.hashtextextended(str(event_id), 27)))
            )

    async def material(self, record_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, RecordMaterial]:
        """Current normalized text and key statements of each record, by record id."""
        if not record_ids:
            return {}
        contents = (
            await self.session.execute(
                select(
                    RecordContent.id, RecordContent.source_record_id, RecordContent.normalized_text
                ).where(
                    RecordContent.source_record_id.in_(record_ids),
                    RecordContent.is_current.is_(True),
                )
            )
        ).all()
        by_content = {content_id: record_id for content_id, record_id, _ in contents}
        statements: dict[uuid.UUID, list[tuple[str, str, str | None]]] = {}
        if by_content:
            rows = (
                await self.session.execute(
                    select(
                        ExtractionRun.content_id,
                        Statement.statement,
                        Statement.modality,
                        Statement.attributed_to,
                    )
                    .join(Statement, Statement.run_id == ExtractionRun.id)
                    .where(ExtractionRun.content_id.in_(list(by_content)))
                    .order_by(ExtractionRun.content_id, Statement.position)
                )
            ).all()
            for content_id, text, modality, attributed in rows:
                statements.setdefault(by_content[content_id], []).append(
                    (text, str(modality), attributed)
                )
        return {
            record_id: RecordMaterial(text, tuple(statements.get(record_id, ())))
            for _, record_id, text in contents
        }

    async def current_claims(self, event_id: uuid.UUID) -> list[Claim]:
        statement = (
            select(Claim)
            .where(Claim.event_id == event_id, Claim.is_current.is_(True))
            .options(selectinload(Claim.evidence))
            .order_by(Claim.created_at, Claim.id)
        )
        return list((await self.session.scalars(statement)).all())

    async def add_reported_claim(
        self, *, event_id: uuid.UUID, key: str, statement: str, model_name: str, version: str
    ) -> Claim:
        claim = Claim(
            event_id=event_id,
            statement=statement[:2000],
            producer=Producer.RULE,
            basis=ClaimBasis.SOURCE_REPORTED,
            claim_key=key[:120],
            model_name=model_name,
            prompt_version=version,
            evidence=[],
        )
        self.session.add(claim)
        await self.session.flush()
        return claim

    async def replace_evidence(self, claim: Claim, rows: Sequence[ClaimEvidence]) -> None:
        await self.session.execute(delete(ClaimEvidence).where(ClaimEvidence.claim_id == claim.id))
        for row in rows:
            row.claim_id = claim.id
            self.session.add(row)
        await self.session.flush()

    async def record_history(
        self,
        claim: Claim,
        *,
        reason: str,
        record_ids: Sequence[uuid.UUID],
        version: str,
        job_id: uuid.UUID | None,
    ) -> None:
        self.session.add(
            ClaimHistory(
                claim_id=claim.id,
                status=claim.status,
                is_current=claim.is_current,
                confidence=claim.confidence,
                supporting_reports=claim.supporting_reports or 0,
                contradicting_reports=claim.contradicting_reports or 0,
                independent_supporting=claim.independent_supporting or 0,
                independent_contradicting=claim.independent_contradicting or 0,
                reason=reason[:2000],
                source_record_ids=list(record_ids),
                verification_version=version,
                job_id=job_id,
            )
        )
        await self.session.flush()

    async def history(self, claim_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, list[ClaimHistory]]:
        if not claim_ids:
            return {}
        rows = await self.session.scalars(
            select(ClaimHistory)
            .where(ClaimHistory.claim_id.in_(claim_ids))
            .order_by(ClaimHistory.claim_id, ClaimHistory.created_at.desc(), ClaimHistory.id)
        )
        out: dict[uuid.UUID, list[ClaimHistory]] = {}
        for row in rows:
            out.setdefault(row.claim_id, []).append(row)
        return out


@dataclass(frozen=True, slots=True)
class CorrelationMaterial:
    text: str
    entities: tuple[tuple[str, str], ...]  # (entity_type, normalized name)


CORRELATION_ENTITY_TYPES = ("organization", "company", "location", "industry")


class CorrelationRepository:
    """Event correlations (ADR-0028) and the record material they are computed from."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_events(self, event_ids: Sequence[uuid.UUID]) -> None:
        """Serialize correlation of the same events across concurrent jobs (sorted)."""
        for event_id in sorted(set(event_ids)):
            await self.session.execute(
                select(func.pg_advisory_xact_lock(func.hashtextextended(str(event_id), 28)))
            )

    async def material(
        self, record_ids: Sequence[uuid.UUID]
    ) -> dict[uuid.UUID, CorrelationMaterial]:
        """Current normalized text and named entities of each record, by record id."""
        if not record_ids:
            return {}
        contents = (
            await self.session.execute(
                select(
                    RecordContent.id, RecordContent.source_record_id, RecordContent.normalized_text
                ).where(
                    RecordContent.source_record_id.in_(sorted(set(record_ids))),
                    RecordContent.is_current.is_(True),
                )
            )
        ).all()
        by_content = {content_id: record_id for content_id, record_id, _ in contents}
        entities: dict[uuid.UUID, list[tuple[str, str]]] = {}
        if by_content:
            rows = (
                await self.session.execute(
                    select(
                        ExtractedEntity.content_id,
                        ExtractedEntity.entity_type,
                        ExtractedEntity.normalized,
                    )
                    .where(
                        ExtractedEntity.content_id.in_(list(by_content)),
                        ExtractedEntity.entity_type.in_(CORRELATION_ENTITY_TYPES),
                    )
                    .order_by(ExtractedEntity.content_id, ExtractedEntity.id)
                )
            ).all()
            for content_id, entity_type, normalized in rows:
                entities.setdefault(by_content[content_id], []).append((entity_type, normalized))
        return {
            record_id: CorrelationMaterial(text, tuple(entities.get(record_id, ())))
            for _, record_id, text in contents
        }

    async def for_events(
        self, event_ids: Sequence[uuid.UUID], *, active_only: bool
    ) -> Sequence[EventCorrelation]:
        """Correlations with either end in ``event_ids``, strongest first."""
        if not event_ids:
            return []
        ids = list(event_ids)
        statement = select(EventCorrelation).where(
            or_(EventCorrelation.from_event_id.in_(ids), EventCorrelation.to_event_id.in_(ids))
        )
        if active_only:
            statement = statement.where(EventCorrelation.is_active.is_(True))
        statement = statement.order_by(EventCorrelation.confidence.desc(), EventCorrelation.id)
        return (await self.session.scalars(statement)).all()

    async def upsert(self, rows: Sequence[dict[str, Any]]) -> None:
        """Insert correlations, or refresh the stored one for the same ordered pair and
        relation type (it becomes active again with the new label and evidence)."""
        if not rows:
            return
        statement = pg_insert(EventCorrelation).values(list(rows))
        refreshed = {
            name: statement.excluded[name]
            for name in (
                "label",
                "confidence",
                "explanation",
                "evidence",
                "supporting_record_ids",
                "rule_version",
                "evaluated_at",
                "expires_at",
                "job_id",
            )
        }
        await self.session.execute(
            statement.on_conflict_do_update(
                constraint="uq_analysis_event_correlation",
                set_={
                    **refreshed,
                    "is_active": True,
                    "inactive_reason": None,
                    "updated_at": func.now(),
                },
            )
        )

    async def deactivate(
        self, correlation_ids: Sequence[uuid.UUID], *, reason: str, now: datetime
    ) -> None:
        if not correlation_ids:
            return
        await self.session.execute(
            update(EventCorrelation)
            .where(EventCorrelation.id.in_(list(correlation_ids)))
            .values(is_active=False, inactive_reason=reason[:400], updated_at=now)
            .execution_options(synchronize_session=False)
        )

    async def due(self, now: datetime, *, limit: int) -> Sequence[EventCorrelation]:
        """Active correlations past their expiry, oldest first."""
        statement = (
            select(EventCorrelation)
            .where(EventCorrelation.is_active.is_(True), EventCorrelation.expires_at <= now)
            .order_by(EventCorrelation.expires_at, EventCorrelation.id)
            .limit(limit)
        )
        return (await self.session.scalars(statement)).all()


@dataclass(frozen=True, slots=True)
class MentionRow:
    """One extracted entity in a record's current content, with the text around it."""

    source_record_id: uuid.UUID
    entity_type: str
    surface_text: str
    normalized: str
    confidence: float
    uncertain: bool
    method: str
    char_start: int | None
    char_end: int | None
    text: str  # the record's current normalized text (to quote from)


class ImpactRepository:
    """Reads for the Global Impact Graph (ADR-0031): entity mentions in records' current
    content and the events most often correlated."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def mentions(
        self, record_ids: Sequence[uuid.UUID], entity_types: Sequence[str]
    ) -> list[MentionRow]:
        """Entities of ``entity_types`` extracted from the records' current content."""
        if not record_ids:
            return []
        statement = (
            select(
                RecordContent.source_record_id,
                ExtractedEntity.entity_type,
                ExtractedEntity.surface_text,
                ExtractedEntity.normalized,
                ExtractedEntity.confidence,
                ExtractedEntity.uncertain,
                ExtractedEntity.method,
                ExtractedEntity.char_start,
                ExtractedEntity.char_end,
                RecordContent.normalized_text,
            )
            .join(RecordContent, RecordContent.id == ExtractedEntity.content_id)
            .where(
                RecordContent.source_record_id.in_(sorted(set(record_ids))),
                RecordContent.is_current.is_(True),
                ExtractedEntity.entity_type.in_(list(entity_types)),
            )
            .order_by(RecordContent.source_record_id, ExtractedEntity.id)
        )
        return [
            MentionRow(r[0], r[1], r[2], r[3], float(r[4]), r[5], r[6], r[7], r[8], r[9])
            for r in (await self.session.execute(statement))
        ]

    async def records_mentioning(
        self, entity_types: Sequence[str], key: str, *, limit: int
    ) -> list[uuid.UUID]:
        """Records whose current content names the entity (case-insensitive), newest
        content first."""
        statement = (
            select(RecordContent.source_record_id, func.max(RecordContent.created_at))
            .join(ExtractedEntity, ExtractedEntity.content_id == RecordContent.id)
            .where(
                RecordContent.is_current.is_(True),
                ExtractedEntity.entity_type.in_(list(entity_types)),
                func.lower(ExtractedEntity.normalized) == key.lower(),
            )
            .group_by(RecordContent.source_record_id)
            .order_by(func.max(RecordContent.created_at).desc(), RecordContent.source_record_id)
            .limit(limit)
        )
        return [r[0] for r in (await self.session.execute(statement))]

    async def most_correlated(self, now: datetime, *, limit: int) -> list[tuple[uuid.UUID, int]]:
        """Events with the most active, unexpired correlations (either end)."""
        live = and_(EventCorrelation.is_active.is_(True), EventCorrelation.expires_at > now)
        ends = (
            select(EventCorrelation.from_event_id.label("event_id"))
            .where(live)
            .union_all(select(EventCorrelation.to_event_id.label("event_id")).where(live))
            .subquery()
        )
        statement = (
            select(ends.c.event_id, func.count())
            .group_by(ends.c.event_id)
            .order_by(func.count().desc(), ends.c.event_id)
            .limit(limit)
        )
        return [(r[0], int(r[1])) for r in (await self.session.execute(statement))]
