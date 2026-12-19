"""API schemas of the analysis module (admin pipeline API)."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from worldnexus.modules.analysis.models import JobStatus, StageStatus


class StageVersion(BaseModel):
    stage: str
    version: str


class StageHealth(BaseModel):
    stage: str
    version: str
    succeeded_last_24h: int
    mean_duration_ms_last_24h: float | None
    failed_last_24h: int


class PipelineHealth(BaseModel):
    """The processing pipeline at a glance (ADR-0024)."""

    pipeline_version: str
    status: str = Field(description="ok | degraded (failures in the last hour) | stalled | idle")
    jobs_by_status: dict[str, int]
    finished_last_hour: dict[str, int]
    oldest_due_job_created_at: datetime | None
    last_succeeded_at: datetime | None
    stages: list[StageHealth]
    feed_cursor: datetime | None
    llm_provider: str = Field(description="none, or the provider kind; never a credential")
    llm_model: str | None
    llm_configuration_error: str | None
    checked_at: datetime


class JobOut(BaseModel):
    id: uuid.UUID
    source_record_id: uuid.UUID
    source: str | None = Field(description="source slug / external id of the record")
    content_hash: str
    pipeline_version: str
    status: JobStatus
    attempts: int
    max_attempts: int
    next_attempt_at: datetime
    last_error: str | None
    last_error_stage: str | None
    created_at: datetime
    updated_at: datetime
    finished_at: datetime | None


class StageRunOut(BaseModel):
    id: uuid.UUID
    stage: str
    stage_version: str
    attempt: int
    status: StageStatus
    started_at: datetime
    finished_at: datetime
    duration_ms: int
    error_type: str | None
    error_message: str | None
    # Any: the stage's stored output (JSON).
    output: dict[str, Any] | None


class JobDetail(JobOut):
    stage_runs: list[StageRunOut]


class JobPage(BaseModel):
    items: list[JobOut]
    next_cursor: str | None = Field(description="Pass as `cursor` for the next page")


class RetryResult(BaseModel):
    requeued: int


class AskRequest(BaseModel):
    """A question for the AI analyst."""

    question: str = Field(min_length=3, max_length=500)
    event_ids: list[uuid.UUID] = Field(
        default_factory=list,
        max_length=2,
        description="Two event ids to explain how they relate; otherwise leave empty",
    )


# --- evidence and verification (ADR-0027) ---------------------------------------------


class EvidenceOut(BaseModel):
    source_record_id: uuid.UUID
    source_name: str
    source_url: str | None
    source_type: str = Field(description="primary | official | news | aggregator | unknown")
    stance: str = Field(description="supports | refutes | context")
    label: str | None = Field(
        description="primary_source | secondary_reporting | official_statement |"
        " unverified_report; never 'verified'"
    )
    excerpt: str | None
    modality: str | None = Field(description="asserted | reported | speculative")
    published_at: datetime | None
    retrieved_at: datetime | None
    origin_key: str | None = Field(description="Records with the same origin are one source")
    origin_note: str | None
    quality: str | None = Field(description="high | medium | low")
    quality_flags: list[str]


class ClaimHistoryOut(BaseModel):
    at: datetime
    status: str
    is_current: bool
    confidence: float | None
    supporting_reports: int
    contradicting_reports: int
    independent_supporting: int
    independent_contradicting: int
    reason: str
    verification_version: str


class ClaimOut(BaseModel):
    id: uuid.UUID
    statement: str
    basis: str = Field(description="source_reported | rule_derived | ai_inference")
    status: str = Field(description="unverified | supported | disputed | refuted")
    confidence: float | None
    confidence_rationale: str | None
    supporting_reports: int | None
    contradicting_reports: int | None
    independent_supporting: int | None
    independent_contradicting: int | None
    producer: str
    model_name: str | None
    prompt_version: str | None
    assessed_at: datetime | None
    evidence: list[EvidenceOut]
    history: list[ClaimHistoryOut]


class OriginOut(BaseModel):
    key: str
    note: str | None
    source_record_ids: list[uuid.UUID]
    source_names: list[str]


class EventEvidence(BaseModel):
    """Every current claim about an event, with the records behind it (ADR-0027)."""

    event_id: uuid.UUID
    claims: list[ClaimOut]
    origins: list[OriginOut] = Field(
        description="Independent origins among the cited records: copies count once"
    )
    reports: int = Field(description="Distinct source records cited as evidence")
    assessed_at: datetime | None
