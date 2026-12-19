"""Operator view of background workers (ADR-0037): ``GET /api/v1/admin/workers``."""

from datetime import UTC, datetime, timedelta
from typing import Final

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from redis.exceptions import RedisError

from worldnexus.api.admin import require_admin
from worldnexus.api.dependencies import DbSessionDep, RedisDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.core.errors import AppError
from worldnexus.modules.sources import ingestion_run_counts
from worldnexus.workers.heartbeat import HEARTBEAT_INTERVAL_SECONDS, read_heartbeats

router = APIRouter(prefix="/admin/workers", tags=["admin"], dependencies=[Depends(require_admin)])

# A queue whose heartbeat is older than this is reported stale (three missed beats).
STALE_AFTER: Final = timedelta(seconds=3 * HEARTBEAT_INTERVAL_SECONDS)


class WorkersUnavailableError(AppError):
    status_code = 503
    title = "Service Unavailable"
    code = "workers_unavailable"


class QueueHealth(BaseModel):
    queue: str
    status: str = Field(description="ok | stale | missing (no heartbeat in the last day)")
    last_heartbeat_at: datetime | None
    age_seconds: float | None


class IngestionRunCount(BaseModel):
    provider: str
    status: str
    runs: int


class WorkersOut(BaseModel):
    status: str = Field(description="ok when every queue has a fresh heartbeat, else degraded")
    queues: list[QueueHealth]
    ingestion_runs_last_24h: list[IngestionRunCount]


@router.get("", summary="Background worker health")
async def get_workers(
    session: DbSessionDep, redis: RedisDep, response: Response
) -> ApiResponse[WorkersOut]:
    """Heartbeat age per Celery queue (beat sends a heartbeat through every queue each
    minute) and ingestion runs of the last 24 hours by provider and outcome."""
    response.headers["Cache-Control"] = "no-store"
    now = datetime.now(UTC)
    try:
        beats = await read_heartbeats(redis)
    except RedisError as exc:
        raise WorkersUnavailableError(detail="Worker heartbeats are unavailable.") from exc
    queues = []
    for queue, beat in beats.items():
        age = (now - beat).total_seconds() if beat is not None else None
        status = (
            "missing" if age is None else ("stale" if age > STALE_AFTER.total_seconds() else "ok")
        )
        queues.append(
            QueueHealth(queue=queue, status=status, last_heartbeat_at=beat, age_seconds=age)
        )
    counts = await ingestion_run_counts(session, since=now - timedelta(hours=24))
    return envelope(
        WorkersOut(
            status="ok" if all(q.status == "ok" for q in queues) else "degraded",
            queues=queues,
            ingestion_runs_last_24h=[
                IngestionRunCount(provider=p, status=s, runs=n)
                for (p, s), n in sorted(counts.items())
            ],
        )
    )
