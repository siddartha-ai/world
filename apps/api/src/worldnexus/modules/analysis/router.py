"""Operator routes for the processing pipeline (ADR-0024). HTTP concerns only.

Mounted at ``/api/v1/admin/pipeline``. Every route needs
``Authorization: Bearer <ADMIN_API_TOKEN>``; without a configured token the
admin API does not exist (404), so it is never open by accident.
"""

import hmac
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Query, Response

from worldnexus.api.dependencies import DbSessionDep, SettingsDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.core.errors import AppError
from worldnexus.modules.analysis import service
from worldnexus.modules.analysis.models import JobStatus
from worldnexus.modules.analysis.schemas import JobDetail, JobPage, PipelineHealth, RetryResult


class AdminDisabledError(AppError):
    status_code = 404
    title = "Not Found"
    code = "not_found"


class AdminUnauthorizedError(AppError):
    status_code = 401
    title = "Unauthorized"
    code = "unauthorized"


def require_admin(
    settings: SettingsDep,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    token = settings.admin_api_token
    if token is None:
        raise AdminDisabledError("The admin API is disabled (ADMIN_API_TOKEN is not set).")
    scheme, _, value = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(
        value.strip().encode(), token.get_secret_value().encode()
    ):
        raise AdminUnauthorizedError("A valid admin bearer token is required.")


router = APIRouter(prefix="/admin/pipeline", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("", summary="Processing pipeline health")
async def get_pipeline_health(
    session: DbSessionDep, settings: SettingsDep, response: Response
) -> ApiResponse[PipelineHealth]:
    """Job counts by status, failures and mean duration per stage over 24 hours, the
    oldest waiting job, the change-feed position and the configured model provider
    (never its credential)."""
    response.headers["Cache-Control"] = "no-store"
    return envelope(await service.pipeline_health(session, settings))


@router.get("/jobs", summary="List processing jobs")
async def list_jobs(
    session: DbSessionDep,
    response: Response,
    status: Annotated[list[JobStatus] | None, Query(description="Repeat to combine")] = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ApiResponse[JobPage]:
    """Jobs, most recently changed first, e.g. ``?status=failed&status=dead``."""
    response.headers["Cache-Control"] = "no-store"
    return envelope(await service.list_jobs(session, statuses=status, cursor=cursor, limit=limit))


@router.get("/jobs/{job_id}", summary="Get a processing job and its stage runs")
async def get_job(
    job_id: Annotated[uuid.UUID, Path()], session: DbSessionDep, response: Response
) -> ApiResponse[JobDetail]:
    response.headers["Cache-Control"] = "no-store"
    return envelope(await service.get_job(session, job_id))


@router.post("/jobs/{job_id}/retry", summary="Retry a failed or dead job")
async def retry_job(
    job_id: Annotated[uuid.UUID, Path()], session: DbSessionDep
) -> ApiResponse[RetryResult]:
    """Puts the job back in the queue now. Stages that already succeeded are reused."""
    return envelope(await service.retry_job(session, job_id, now=datetime.now(UTC)))


@router.post("/jobs/retry-dead", summary="Retry every dead job")
async def retry_dead(session: DbSessionDep) -> ApiResponse[RetryResult]:
    return envelope(await service.retry_dead_jobs(session, now=datetime.now(UTC)))
