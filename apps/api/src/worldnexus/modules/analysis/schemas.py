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
