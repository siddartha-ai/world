"""Analysis module tables: the processing pipeline, its derived content, summaries and claims.

Private to the module. Holds derived content, stored apart from source data
(ADR-0010): every AI- or rule-produced row records its model (or rule set) and
prompt (or template) version, and every claim cites source records through
``analysis_claim_evidence``. Foreign keys go only to the spine modules
``events`` and ``sources``. The processing pipeline tables are described in
ADR-0024 and docs/architecture/intelligence-pipeline.md; extraction runs and
statements in ADR-0025; analyst answers in ADR-0026; claim verification in
ADR-0027; event correlations in ADR-0028.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from worldnexus.db import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from worldnexus.db.types import http_url, non_blank, text_enum, unit_interval


class Producer(StrEnum):
    AI = "ai"
    HUMAN = "human"
    RULE = "rule"  # deterministic rules; model_name names the rule set


class ClaimStatus(StrEnum):
    UNVERIFIED = "unverified"
    SUPPORTED = "supported"
    DISPUTED = "disputed"
    REFUTED = "refuted"


class EvidenceStance(StrEnum):
    SUPPORTS = "supports"
    REFUTES = "refutes"
    CONTEXT = "context"


class ClaimBasis(StrEnum):
    """Where a claim comes from (ADR-0027)."""

    SOURCE_REPORTED = "source_reported"  # a statement the sources make (e.g. a death toll)
    RULE_DERIVED = "rule_derived"  # a WorldNexus template sentence built from stored fields
    AI_INFERENCE = "ai_inference"  # written by a language model from cited passages


class EvidenceLabel(StrEnum):
    """Who speaks in a cited record. Never "verified" (ADR-0027); a model-written claim is
    labelled by its basis (``ai_inference``), not through its evidence."""

    PRIMARY_SOURCE = "primary_source"
    SECONDARY_REPORTING = "secondary_reporting"
    OFFICIAL_STATEMENT = "official_statement"
    UNVERIFIED_REPORT = "unverified_report"


class EvidenceQuality(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


# Shared CHECK: machine output (a model or a rule set) must say what produced it and
# which prompt or template version.
_AI_IS_ATTRIBUTED = "producer = 'human' OR (model_name IS NOT NULL AND prompt_version IS NOT NULL)"
_LANGUAGE_TAG = "language ~ '^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$'"


class EventSummary(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A summary of an event in one language. At most one current summary per language."""

    __tablename__ = "analysis_event_summary"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="CASCADE"), nullable=False
    )
    language: Mapped[str] = mapped_column(String(35), nullable=False)
    summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    producer: Mapped[Producer] = mapped_column(text_enum(Producer, "producer"), nullable=False)
    model_provider: Mapped[str | None] = mapped_column(String(100))
    model_name: Mapped[str | None] = mapped_column(String(200))
    prompt_version: Mapped[str | None] = mapped_column(String(100))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    claims: Mapped[list["Claim"]] = relationship(back_populates="summary", passive_deletes=True)

    __table_args__ = (
        Index("ix_analysis_event_summary_event_id", "event_id"),
        Index(
            "uq_analysis_event_summary_current",
            "event_id",
            "language",
            unique=True,
            postgresql_where=text("is_current"),
        ),
        CheckConstraint(_LANGUAGE_TAG, name="language_tag"),
        CheckConstraint(non_blank("summary_text"), name="summary_text_not_blank"),
        CheckConstraint("char_length(summary_text) <= 20000", name="summary_text_length"),
        CheckConstraint(_AI_IS_ATTRIBUTED, name="ai_is_attributed"),
    )


class Claim(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A single checkable statement about an event."""

    __tablename__ = "analysis_claim"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="CASCADE"), nullable=False
    )
    summary_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analysis_event_summary.id", ondelete="SET NULL")
    )
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ClaimStatus] = mapped_column(
        text_enum(ClaimStatus, "status"),
        nullable=False,
        server_default=ClaimStatus.UNVERIFIED.value,
    )
    producer: Mapped[Producer] = mapped_column(text_enum(Producer, "producer"), nullable=False)
    model_name: Mapped[str | None] = mapped_column(String(200))
    prompt_version: Mapped[str | None] = mapped_column(String(100))
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    # --- verification (ADR-0027) ---
    basis: Mapped[ClaimBasis] = mapped_column(
        text_enum(ClaimBasis, "basis"),
        nullable=False,
        server_default=ClaimBasis.RULE_DERIVED.value,
    )
    # Set for source-reported claims: e.g. "deaths=12"; unique per event while current.
    claim_key: Mapped[str | None] = mapped_column(String(120))
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    supporting_reports: Mapped[int | None] = mapped_column(Integer)
    contradicting_reports: Mapped[int | None] = mapped_column(Integer)
    independent_supporting: Mapped[int | None] = mapped_column(Integer)
    independent_contradicting: Mapped[int | None] = mapped_column(Integer)
    confidence_rationale: Mapped[str | None] = mapped_column(Text)
    assessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verification_version: Mapped[str | None] = mapped_column(String(32))

    summary: Mapped[EventSummary | None] = relationship(back_populates="claims")
    evidence: Mapped[list["ClaimEvidence"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        Index("ix_analysis_claim_event_id_status", "event_id", "status"),
        Index("ix_analysis_claim_summary_id", "summary_id"),
        Index(
            "uq_analysis_claim_current_key",
            "event_id",
            "claim_key",
            unique=True,
            postgresql_where=text("is_current AND claim_key IS NOT NULL"),
        ),
        CheckConstraint(non_blank("statement"), name="statement_not_blank"),
        CheckConstraint(
            "(basis = 'source_reported') = (claim_key IS NOT NULL)", name="key_for_source_claims"
        ),
        CheckConstraint("basis <> 'ai_inference' OR producer = 'ai'", name="ai_basis_is_ai"),
        CheckConstraint(
            "supporting_reports >= 0 AND contradicting_reports >= 0"
            " AND independent_supporting >= 0 AND independent_contradicting >= 0",
            name="counts_non_negative",
        ),
        # Never more independent origins than reports.
        CheckConstraint(
            "independent_supporting <= supporting_reports"
            " AND independent_contradicting <= contradicting_reports",
            name="independent_at_most_reports",
        ),
        CheckConstraint("char_length(statement) <= 2000", name="statement_length"),
        CheckConstraint(unit_interval("confidence"), name="confidence_range"),
        CheckConstraint(_AI_IS_ATTRIBUTED, name="ai_is_attributed"),
    )


class ClaimEvidence(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A source record cited for or against a claim, with the quoted excerpt."""

    __tablename__ = "analysis_claim_evidence"

    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analysis_claim.id", ondelete="CASCADE"), nullable=False
    )
    # RESTRICT: cited evidence cannot be deleted while a claim relies on it.
    source_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sources_source_record.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    stance: Mapped[EvidenceStance] = mapped_column(
        text_enum(EvidenceStance, "stance"), nullable=False
    )
    excerpt: Mapped[str | None] = mapped_column(Text)
    # --- verification (ADR-0027); null until the claim is assessed ---
    label: Mapped[EvidenceLabel | None] = mapped_column(text_enum(EvidenceLabel, "label"))
    # Records with the same origin are one source, however many copies (ADR-0027).
    origin_key: Mapped[str | None] = mapped_column(String(300))
    origin_note: Mapped[str | None] = mapped_column(String(500))
    modality: Mapped[str | None] = mapped_column(String(16))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    quality: Mapped[EvidenceQuality | None] = mapped_column(text_enum(EvidenceQuality, "quality"))
    quality_flags: Mapped[list[str]] = mapped_column(
        ARRAY(String(40)), nullable=False, server_default=text("'{}'::varchar[]")
    )

    claim: Mapped[Claim] = relationship(back_populates="evidence")

    __table_args__ = (
        UniqueConstraint("claim_id", "source_record_id", name="uq_analysis_claim_evidence_pair"),
        CheckConstraint(
            "excerpt IS NULL OR (btrim(excerpt) <> '' AND char_length(excerpt) <= 2000)",
            name="excerpt_text",
        ),
        CheckConstraint(
            "modality IS NULL OR modality IN ('asserted', 'reported', 'speculative')",
            name="modality_known",
        ),
    )


class ClaimHistory(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Provenance history: one row each time a claim's assessment changes (ADR-0027)."""

    __tablename__ = "analysis_claim_history"

    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analysis_claim.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[ClaimStatus] = mapped_column(text_enum(ClaimStatus, "status"), nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    supporting_reports: Mapped[int] = mapped_column(Integer, nullable=False)
    contradicting_reports: Mapped[int] = mapped_column(Integer, nullable=False)
    independent_supporting: Mapped[int] = mapped_column(Integer, nullable=False)
    independent_contradicting: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    source_record_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), nullable=False
    )
    verification_version: Mapped[str] = mapped_column(String(32), nullable=False)
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analysis_processing_job.id", ondelete="SET NULL")
    )

    __table_args__ = (
        Index("ix_analysis_claim_history_claim_id_created_at", "claim_id", "created_at"),
        Index("ix_analysis_claim_history_job_id", "job_id"),
        CheckConstraint(non_blank("reason"), name="reason_not_blank"),
        CheckConstraint(unit_interval("confidence"), name="confidence_range"),
    )


# --- intelligence processing pipeline (ADR-0024) --------------------------------------


class JobStatus(StrEnum):
    PENDING = "pending"  # waiting to run (new, or retrying after next_attempt_at)
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"  # a stage raised; retried automatically after next_attempt_at
    DEAD = "dead"  # failed max_attempts times; retried only on request
    SUPERSEDED = "superseded"  # the record changed before the job ran; a newer job exists


class StageStatus(StrEnum):
    SUCCEEDED = "succeeded"
    SKIPPED = "skipped"  # nothing to do (e.g. the record has no text or no event)
    FAILED = "failed"


class Modality(StrEnum):
    """What the text commits to about a statement (ADR-0025). Not whether it is true."""

    ASSERTED = "asserted"  # stated in the text's own voice
    REPORTED = "reported"  # attributed to someone
    SPECULATIVE = "speculative"  # hedged, predicted, rumoured or unconfirmed


class LinkType(StrEnum):
    """How two events relate, as the relationship stage found it. Never causal."""

    SAME_INCIDENT = "same_incident"  # grouped as duplicate reports (ADR-0021)
    POSSIBLY_SAME_INCIDENT = "possibly_same_incident"  # possible duplicate, not grouped
    SHARED_ACTOR = "shared_actor"  # name the same organization or person, close in time
    CO_LOCATED = "co_located"  # close in place and time, different report groups


class PipelineCursor(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Where the pipeline last read the source record change feed."""

    __tablename__ = "analysis_pipeline_cursor"

    name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    position_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    position_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class ProcessingJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One run of the pipeline over one version of one source record.

    Unique per ``(source_record_id, content_hash, pipeline_version)``: the same
    content is never processed twice by the same pipeline version.
    """

    __tablename__ = "analysis_processing_job"

    source_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sources_source_record.id", ondelete="RESTRICT"),
        nullable=False,
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    pipeline_version: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[JobStatus] = mapped_column(
        text_enum(JobStatus, "status"), nullable=False, server_default=JobStatus.PENDING.value
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_by: Mapped[str | None] = mapped_column(String(200))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    last_error_stage: Mapped[str | None] = mapped_column(String(64))

    __table_args__ = (
        UniqueConstraint(
            "source_record_id",
            "content_hash",
            "pipeline_version",
            name="uq_analysis_processing_job_record_version",
        ),
        Index("ix_analysis_processing_job_due", "status", "next_attempt_at"),
        Index("ix_analysis_processing_job_updated_at", "updated_at"),
        CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="content_hash_sha256"),
        CheckConstraint("attempts >= 0 AND max_attempts >= 1", name="attempts_range"),
        CheckConstraint(
            "status NOT IN ('failed', 'dead') OR last_error IS NOT NULL", name="failure_has_error"
        ),
        CheckConstraint(
            "(status = 'running') = (locked_at IS NOT NULL)", name="locked_iff_running"
        ),
    )


class StageRun(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One execution of one stage for one job: status, timing, version and output."""

    __tablename__ = "analysis_stage_run"

    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("analysis_processing_job.id", ondelete="CASCADE"),
        nullable=False,
    )
    stage: Mapped[str] = mapped_column(String(64), nullable=False)
    stage_version: Mapped[str] = mapped_column(String(32), nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[StageStatus] = mapped_column(text_enum(StageStatus, "status"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    # Any: the stage's validated output model, dumped as JSON (bounded in size).
    output: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    error_type: Mapped[str | None] = mapped_column(String(200))
    error_message: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        Index("ix_analysis_stage_run_job_stage", "job_id", "stage"),
        Index(
            "ix_analysis_stage_run_failed",
            "created_at",
            postgresql_where=text("status = 'failed'"),
        ),
        CheckConstraint("status <> 'failed' OR error_message IS NOT NULL", name="failed_has_error"),
        CheckConstraint("finished_at >= started_at AND duration_ms >= 0", name="timing"),
    )


class RecordContent(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """The text extracted from one version of a source record, kept as extracted
    (``original_fields``) and normalized. Never edited after it is written."""

    __tablename__ = "analysis_record_content"

    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("analysis_processing_job.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    source_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sources_source_record.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # Any: [{"field": <payload path>, "text": <as published>}, ...]
    original_fields: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    normalized_text: Mapped[str] = mapped_column(Text, nullable=False)
    # SHA-256 of normalized_text: finds records that carry exactly the same text.
    normalized_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(35), nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    __table_args__ = (
        Index(
            "uq_analysis_record_content_current",
            "source_record_id",
            unique=True,
            postgresql_where=text("is_current"),
        ),
        CheckConstraint("jsonb_typeof(original_fields) = 'array'", name="original_fields_array"),
    )


class RecordTranslation(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A machine translation of one record's normalized text (ADR-0039).

    Labelled and kept apart from the original, which it never replaces:
    evidence and citations always quote ``analysis_record_content``. Rows that
    failed a check are kept with ``passed`` false, with the checks in ``checks``.
    """

    __tablename__ = "analysis_translation"

    content_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("analysis_record_content.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_language: Mapped[str] = mapped_column(String(35), nullable=False)
    model_source_language: Mapped[str | None] = mapped_column(String(35))
    target_language: Mapped[str] = mapped_column(String(35), nullable=False)
    translated_text: Mapped[str] = mapped_column(Text, nullable=False)
    method: Mapped[str] = mapped_column(String(32), nullable=False)
    model_name: Mapped[str] = mapped_column(String(200), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # Any: TranslationChecks.as_dict() (numbers, length ratio, flags).
    checks: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)

    __table_args__ = (
        UniqueConstraint("content_id", "target_language"),
        CheckConstraint("method IN ('model')", name="method_known"),
        CheckConstraint("jsonb_typeof(checks) = 'object'", name="checks_object"),
        CheckConstraint("btrim(translated_text) <> ''", name="translated_text_not_blank"),
    )


class Classification(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """The category of one record's content, as the classification stage found it."""

    __tablename__ = "analysis_classification"

    content_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("analysis_record_content.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    category: Mapped[str | None] = mapped_column(String(64))
    subcategory: Mapped[str | None] = mapped_column(String(64))
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    uncertain: Mapped[bool] = mapped_column(Boolean, nullable=False)
    method: Mapped[str] = mapped_column(String(32), nullable=False)
    classifier_version: Mapped[str] = mapped_column(String(100), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    # Any: method-specific facts (matched terms, provider category, model metadata).
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)

    __table_args__ = (
        CheckConstraint(unit_interval("confidence"), name="confidence_range"),
        CheckConstraint(
            "subcategory IS NULL OR category IS NOT NULL", name="subcategory_needs_category"
        ),
    )


class ExtractedEntity(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A named thing found in one record's content, with where it was found."""

    __tablename__ = "analysis_extracted_entity"

    content_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("analysis_record_content.id", ondelete="CASCADE"),
        nullable=False,
    )
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    surface_text: Mapped[str] = mapped_column(String(500), nullable=False)
    normalized: Mapped[str] = mapped_column(String(500), nullable=False)
    char_start: Mapped[int | None] = mapped_column(Integer)
    char_end: Mapped[int | None] = mapped_column(Integer)
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    uncertain: Mapped[bool] = mapped_column(Boolean, nullable=False)
    method: Mapped[str] = mapped_column(String(32), nullable=False)
    extractor_version: Mapped[str] = mapped_column(String(100), nullable=False)
    # Any: type-specific facts (ISO code, resolved datetime, reason for uncertainty).
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)

    __table_args__ = (
        Index("ix_analysis_extracted_entity_content_id", "content_id"),
        Index("ix_analysis_extracted_entity_type_normalized", "entity_type", "normalized"),
        CheckConstraint(unit_interval("confidence"), name="confidence_range"),
        CheckConstraint(non_blank("surface_text"), name="surface_text_not_blank"),
        CheckConstraint(
            "(char_start IS NULL) = (char_end IS NULL) AND (char_start IS NULL OR "
            "(char_start >= 0 AND char_end > char_start))",
            name="span",
        ),
    )


class EvidencePassage(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A passage of a record's normalized text: the unit the analyst retrieves and cites.

    Provenance fields are copied in when the passage is stored so retrieval
    needs no other module's tables; ``is_current`` is false once a newer
    version of the record has been processed.
    """

    __tablename__ = "analysis_evidence_passage"

    content_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("analysis_record_content.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sources_source_record.id", ondelete="RESTRICT"),
        nullable=False,
    )
    event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="SET NULL")
    )
    source_slug: Mapped[str] = mapped_column(String(64), nullable=False)
    source_name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    category: Mapped[str | None] = mapped_column(String(64))
    country_codes: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )
    field: Mapped[str] = mapped_column(String(200), nullable=False)
    passage_index: Mapped[int] = mapped_column(Integer, nullable=False)
    char_start: Mapped[int] = mapped_column(Integer, nullable=False)
    char_end: Mapped[int] = mapped_column(Integer, nullable=False)
    passage: Mapped[str] = mapped_column(Text, nullable=False)
    # Markers such as "instruction_like" (text that reads like an instruction to a model).
    flags: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('english'::regconfig, passage)", persisted=True)
    )

    __table_args__ = (
        UniqueConstraint("content_id", "passage_index", name="uq_analysis_evidence_passage_index"),
        Index("ix_analysis_evidence_passage_search", "search_vector", postgresql_using="gin"),
        Index("ix_analysis_evidence_passage_source_record_id", "source_record_id"),
        Index("ix_analysis_evidence_passage_event_id", "event_id"),
        Index(
            "ix_analysis_evidence_passage_current_time",
            "occurred_at",
            postgresql_where=text("is_current"),
        ),
        Index(
            "ix_analysis_evidence_passage_countries",
            "country_codes",
            postgresql_using="gin",
        ),
        CheckConstraint(non_blank("passage"), name="passage_not_blank"),
        CheckConstraint("char_length(passage) <= 4000", name="passage_length"),
        CheckConstraint("char_start >= 0 AND char_end > char_start", name="span"),
        CheckConstraint(http_url("source_url"), name="source_url_http"),
    )


class EventLink(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A relationship between two events found by the relationship stage, with why."""

    __tablename__ = "analysis_event_link"

    from_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="CASCADE"), nullable=False
    )
    to_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="CASCADE"), nullable=False
    )
    link_type: Mapped[LinkType] = mapped_column(text_enum(LinkType, "link_type"), nullable=False)
    rule: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
    score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    # Any: the facts behind the link (distance, shared names, decision id).
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analysis_processing_job.id", ondelete="SET NULL")
    )

    __table_args__ = (
        UniqueConstraint(
            "from_event_id",
            "to_event_id",
            "link_type",
            "rule_version",
            name="uq_analysis_event_link_pair",
        ),
        Index("ix_analysis_event_link_to_event_id", "to_event_id"),
        Index("ix_analysis_event_link_job_id", "job_id"),
        CheckConstraint("from_event_id <> to_event_id", name="not_self"),
        CheckConstraint(unit_interval("score"), name="score_range"),
    )


class ExtractionRun(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """How one record version's content was interpreted (ADR-0025): by a model
    (verified against the text) or by the rules, with versions, uncertain
    fields, the model's rejected items and the reason for any fallback."""

    __tablename__ = "analysis_extraction_run"

    content_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("analysis_record_content.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("analysis_processing_job.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    method: Mapped[str] = mapped_column(String(16), nullable=False)  # model | rule
    model_name: Mapped[str] = mapped_column(String(200), nullable=False)
    prompt_version: Mapped[str | None] = mapped_column(String(100))
    rules_version: Mapped[str] = mapped_column(String(100), nullable=False)
    event_time_text: Mapped[str | None] = mapped_column(String(200))
    event_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    event_time_precision: Mapped[str | None] = mapped_column(String(16))
    event_time_uncertain: Mapped[bool] = mapped_column(Boolean, nullable=False)
    uncertain_fields: Mapped[list[str]] = mapped_column(ARRAY(String(64)), nullable=False)
    # Any: [{"field", "value", "reason"}, ...] items the model gave that the text does not support.
    rejected: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    fallback_reason: Mapped[str | None] = mapped_column(String(400))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)

    __table_args__ = (
        CheckConstraint("method IN ('model', 'rule')", name="method"),
        CheckConstraint(
            "method = 'rule' OR prompt_version IS NOT NULL", name="model_has_prompt_version"
        ),
        CheckConstraint("jsonb_typeof(rejected) = 'array'", name="rejected_array"),
    )


class Statement(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A key factual statement, verbatim from the stored text, with its modality."""

    __tablename__ = "analysis_statement"

    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("analysis_extraction_run.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    char_start: Mapped[int] = mapped_column(Integer, nullable=False)
    char_end: Mapped[int] = mapped_column(Integer, nullable=False)
    modality: Mapped[Modality] = mapped_column(text_enum(Modality, "modality"), nullable=False)
    attributed_to: Mapped[str | None] = mapped_column(String(200))
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    cues: Mapped[list[str]] = mapped_column(ARRAY(String(40)), nullable=False)
    modality_overridden: Mapped[bool] = mapped_column(Boolean, nullable=False)

    __table_args__ = (
        UniqueConstraint("run_id", "position"),
        CheckConstraint(non_blank("statement"), name="statement_not_blank"),
        CheckConstraint("char_length(statement) <= 2000", name="statement_length"),
        CheckConstraint("char_start >= 0 AND char_end > char_start", name="span"),
    )


class AnalystAnswer(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """An audit record of one analyst answer (ADR-0026): the question, how it was
    answered, which passages were retrieved and which the answer cited."""

    __tablename__ = "analysis_analyst_answer"

    question: Mapped[str] = mapped_column(String(500), nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False)  # model | search | no_evidence
    model_name: Mapped[str | None] = mapped_column(String(200))
    prompt_version: Mapped[str | None] = mapped_column(String(100))
    # Any: the parsed question (countries, category, window, intent).
    interpreted: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    retrieved_passage_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), nullable=False
    )
    cited_passage_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), nullable=False
    )
    insufficient_evidence: Mapped[bool] = mapped_column(Boolean, nullable=False)
    fallback_reason: Mapped[str | None] = mapped_column(String(400))

    __table_args__ = (
        CheckConstraint("mode IN ('model', 'search', 'no_evidence')", name="mode"),
        CheckConstraint(non_blank("question"), name="question_not_blank"),
        CheckConstraint("mode <> 'model' OR model_name IS NOT NULL", name="model_is_named"),
        Index("ix_analysis_analyst_answer_created_at", "created_at"),
    )


class RelationType(StrEnum):
    """Cross-category relationships the correlation rules look for (ADR-0028)."""

    INFRASTRUCTURE_DISRUPTION = "infrastructure_disruption"  # natural hazard -> infrastructure
    COMMODITY_EXPOSURE = "commodity_exposure"  # supply disruption -> commodity market
    SOFTWARE_ECOSYSTEM_EXPOSURE = "software_ecosystem_exposure"  # cyber threat -> software
    INDUSTRY_EXPOSURE = "industry_exposure"  # trade restriction -> industry


class CorrelationLabel(StrEnum):
    """How well a correlation is supported, strongest first. Only the first is causal, and
    only because a source says so."""

    DIRECTLY_DOCUMENTED = "directly_documented"
    STRONGLY_SUPPORTED = "strongly_supported"
    POTENTIAL_ASSOCIATION = "potential_association"
    HYPOTHESIS = "hypothesis"


class EventCorrelation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A cross-category relationship between two events (ADR-0028), from the driver
    (``from_event_id``) to the exposed event, with its label, confidence, evidence and
    explanation. Re-evaluated when either event is processed again or after
    ``expires_at``; a pair that no longer qualifies is kept with ``is_active`` false."""

    __tablename__ = "analysis_event_correlation"

    from_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="CASCADE"), nullable=False
    )
    to_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="CASCADE"), nullable=False
    )
    relation_type: Mapped[RelationType] = mapped_column(
        text_enum(RelationType, "relation_type"), nullable=False
    )
    label: Mapped[CorrelationLabel] = mapped_column(
        text_enum(CorrelationLabel, "label"), nullable=False
    )
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    # Any: the signals behind the label (distance, lag, shared names and terms, quote).
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    supporting_record_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), nullable=False
    )
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    inactive_reason: Mapped[str | None] = mapped_column(String(400))
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analysis_processing_job.id", ondelete="SET NULL")
    )

    __table_args__ = (
        UniqueConstraint(
            "from_event_id", "to_event_id", "relation_type", name="uq_analysis_event_correlation"
        ),
        Index("ix_analysis_event_correlation_to_event_id", "to_event_id"),
        Index("ix_analysis_event_correlation_job_id", "job_id"),
        Index(
            "ix_analysis_event_correlation_active_expiry",
            "expires_at",
            postgresql_where=text("is_active"),
        ),
        CheckConstraint("from_event_id <> to_event_id", name="not_self"),
        CheckConstraint(unit_interval("confidence"), name="confidence_range"),
        CheckConstraint(non_blank("explanation"), name="explanation_not_blank"),
        CheckConstraint("expires_at > evaluated_at", name="expires_after_evaluation"),
        CheckConstraint("is_active OR inactive_reason IS NOT NULL", name="inactive_has_reason"),
    )
