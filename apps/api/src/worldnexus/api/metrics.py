"""Prometheus metrics (ADR-0037): ``GET /metrics`` in the text exposition format.

Request metrics are counted by the request middleware as requests finish. The
rest is read when Prometheus scrapes, so it is always current and costs nothing
between scrapes:

- provider availability, from the provider health records in Redis (ADR-0019);
- ingestion runs of the last 24 hours by provider and outcome, from the database;
- intelligence pipeline jobs by status, from the database (ADR-0024);
- the database connection pool of this process;
- background worker heartbeats per queue, from Redis (written by beat-scheduled tasks).

The endpoint is for the operator's monitoring, not the public: it is not under
``/api``, so the production reverse proxy never routes it, and with
``METRICS_TOKEN`` set it needs ``Authorization: Bearer <token>``. A source that
cannot be read (Redis or the database down) is reported through
``worldnexus_metrics_source_up`` instead of failing the scrape.
"""

import hmac
import logging
from datetime import UTC, datetime, timedelta
from typing import Final

from fastapi import APIRouter, Request, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import QueuePool

from worldnexus.api.dependencies import AppResources
from worldnexus.api.errors import problem_response
from worldnexus.modules.analysis import pipeline_health
from worldnexus.modules.sources import (
    ProviderHealthUnavailableError,
    RedisHealthStore,
    get_provider_registry,
    ingestion_run_counts,
    list_provider_statuses,
)
from worldnexus.workers.heartbeat import read_heartbeats

logger = logging.getLogger(__name__)

METRICS_PATH: Final = "/metrics"
INGESTION_WINDOW: Final = timedelta(hours=24)

# One registry per process, not the library's global one: no default process
# collectors with host details, and tests can read it directly.
REGISTRY: Final = CollectorRegistry(auto_describe=True)

HTTP_REQUESTS: Final = Counter(
    "worldnexus_http_requests",
    "HTTP requests by method, route template and status code.",
    ["method", "route", "status"],
    registry=REGISTRY,
)
HTTP_LATENCY: Final = Histogram(
    "worldnexus_http_request_duration_seconds",
    "Time to answer an HTTP request, by method and route template.",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
    registry=REGISTRY,
)
UNHANDLED_ERRORS: Final = Counter(
    "worldnexus_unhandled_errors",
    "Requests that ended in an unhandled exception (logged with their request ID).",
    ["exception"],
    registry=REGISTRY,
)
PROVIDER_STATUS: Final = Gauge(
    "worldnexus_provider_status",
    "1 for the provider's current status (healthy, degraded, down, rate_limited, unknown,"
    " disabled, not_configured), as observed from real fetches; never probes a provider.",
    ["provider", "status"],
    registry=REGISTRY,
)
PROVIDER_LAST_SUCCESS: Final = Gauge(
    "worldnexus_provider_last_success_timestamp_seconds",
    "Unix time of the provider's last successful fetch.",
    ["provider"],
    registry=REGISTRY,
)
INGESTION_RUNS: Final = Gauge(
    "worldnexus_ingestion_runs_last_24h",
    "Ingestion runs started in the last 24 hours, by provider and status.",
    ["provider", "status"],
    registry=REGISTRY,
)
ANALYSIS_JOBS: Final = Gauge(
    "worldnexus_analysis_jobs",
    "Intelligence pipeline jobs by status.",
    ["status"],
    registry=REGISTRY,
)
DB_POOL: Final = Gauge(
    "worldnexus_db_pool_connections",
    "This process's database connection pool: size, checked_out, overflow, checked_in.",
    ["state"],
    registry=REGISTRY,
)
WORKER_HEARTBEAT_AGE: Final = Gauge(
    "worldnexus_worker_heartbeat_age_seconds",
    "Seconds since a worker on the queue last ran the heartbeat task (absent: never).",
    ["queue"],
    registry=REGISTRY,
)
SOURCE_UP: Final = Gauge(
    "worldnexus_metrics_source_up",
    "1 if the metrics source (redis, database) could be read during this scrape.",
    ["source"],
    registry=REGISTRY,
)


def observe_request(method: str, route: str, status: int, seconds: float) -> None:
    """Count one finished request. ``route`` is a template, so labels stay bounded."""
    HTTP_REQUESTS.labels(method=method, route=route, status=str(status)).inc()
    HTTP_LATENCY.labels(method=method, route=route).observe(seconds)


def observe_unhandled_error(exc: BaseException) -> None:
    UNHANDLED_ERRORS.labels(exception=type(exc).__name__).inc()


async def _collect_redis(resources: AppResources, now: datetime) -> bool:
    try:
        statuses = await list_provider_statuses(
            get_provider_registry(), RedisHealthStore(resources.redis), resources.settings, now=now
        )
        beats = await read_heartbeats(resources.redis)
    except (ProviderHealthUnavailableError, RedisError):
        logger.warning("metrics: redis unavailable")
        return False
    PROVIDER_STATUS.clear()
    PROVIDER_LAST_SUCCESS.clear()
    for status in statuses:
        PROVIDER_STATUS.labels(provider=status.slug, status=status.health.status.value).set(1)
        if status.health.last_success_at is not None:
            PROVIDER_LAST_SUCCESS.labels(provider=status.slug).set(
                status.health.last_success_at.timestamp()
            )
    WORKER_HEARTBEAT_AGE.clear()
    for queue, beat in beats.items():
        if beat is not None:
            WORKER_HEARTBEAT_AGE.labels(queue=queue).set(max((now - beat).total_seconds(), 0.0))
    return True


async def _collect_database(resources: AppResources, now: datetime) -> bool:
    try:
        async with resources.db_session_factory() as session:
            counts = await ingestion_run_counts(session, since=now - INGESTION_WINDOW)
            health = await pipeline_health(session, resources.settings)
    except (SQLAlchemyError, OSError):
        logger.warning("metrics: database unavailable")
        return False
    INGESTION_RUNS.clear()
    for (provider, status), count in counts.items():
        INGESTION_RUNS.labels(provider=provider, status=status).set(count)
    ANALYSIS_JOBS.clear()
    for status, count in health.jobs_by_status.items():
        ANALYSIS_JOBS.labels(status=status).set(count)
    return True


def _collect_pool(resources: AppResources) -> None:
    pool = resources.db_engine.pool
    if isinstance(pool, QueuePool):
        DB_POOL.labels(state="size").set(pool.size())
        DB_POOL.labels(state="checked_out").set(pool.checkedout())
        DB_POOL.labels(state="overflow").set(max(pool.overflow(), 0))
        DB_POOL.labels(state="checked_in").set(pool.checkedin())


async def render(resources: AppResources) -> bytes:
    """Refresh the scrape-time metrics and return the exposition text."""
    now = datetime.now(UTC)
    SOURCE_UP.labels(source="redis").set(1 if await _collect_redis(resources, now) else 0)
    SOURCE_UP.labels(source="database").set(1 if await _collect_database(resources, now) else 0)
    _collect_pool(resources)
    return generate_latest(REGISTRY)


router = APIRouter(include_in_schema=False)


@router.get(METRICS_PATH)
async def metrics(request: Request) -> Response:
    resources: AppResources = request.app.state.resources
    settings = resources.settings
    if not settings.metrics_enabled:
        return problem_response(status_code=404, path=request.url.path)
    if settings.metrics_token is not None:
        expected = f"Bearer {settings.metrics_token.get_secret_value()}"
        given = request.headers.get("authorization", "")
        if not hmac.compare_digest(given.encode(), expected.encode()):
            return problem_response(
                status_code=401, path=request.url.path, headers={"WWW-Authenticate": "Bearer"}
            )
    return Response(await render(resources), media_type=CONTENT_TYPE_LATEST)
