"""Liveness and readiness (ARCHITECTURE.md section 4.3, ADR-0016)."""

import asyncio
import logging
import time
from collections.abc import Awaitable
from typing import Final, Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel, Field

from worldnexus import __version__
from worldnexus.api.dependencies import DbEngineDep, RedisDep, SettingsDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.core.redis import ping_redis
from worldnexus.db import ping_database

CheckStatus = Literal["ok", "unavailable"]

_CHECK_TIMEOUT_SECONDS: Final = 3.0

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/health", tags=["health"])


class Liveness(BaseModel):
    status: Literal["ok"]
    version: str
    environment: str


class DependencyCheck(BaseModel):
    status: CheckStatus
    latency_ms: float = Field(description="Time the check took, in milliseconds")


class Readiness(BaseModel):
    status: CheckStatus
    checks: dict[str, DependencyCheck]


async def _check(name: str, probe: Awaitable[bool]) -> DependencyCheck:
    started = time.perf_counter()
    try:
        healthy = await asyncio.wait_for(probe, timeout=_CHECK_TIMEOUT_SECONDS)
    except Exception as exc:  # any failure (timeout, refused, auth) means "not ready"
        # Log the type only: messages can contain hosts or user names.
        logger.warning(
            "readiness check failed",
            extra={"fields": {"check": name, "error_type": type(exc).__name__}},
        )
        healthy = False
    latency_ms = round((time.perf_counter() - started) * 1000, 2)
    return DependencyCheck(status="ok" if healthy else "unavailable", latency_ms=latency_ms)


@router.get("", summary="Liveness")
async def health(settings: SettingsDep, response: Response) -> ApiResponse[Liveness]:
    """The process is up and serving requests. Touches no backing service."""
    response.headers["Cache-Control"] = "no-store"
    return envelope(
        Liveness(status="ok", version=__version__, environment=settings.environment.value)
    )


@router.get(
    "/ready",
    summary="Readiness",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ApiResponse[Readiness],
            "description": "At least one dependency is unavailable",
        }
    },
)
async def ready(engine: DbEngineDep, redis: RedisDep, response: Response) -> ApiResponse[Readiness]:
    """PostgreSQL and Redis both answer a real round trip (``SELECT 1`` and ``PING``)."""
    database_check, redis_check = await asyncio.gather(
        _check("database", ping_database(engine)),
        _check("redis", ping_redis(redis)),
    )
    checks = {"database": database_check, "redis": redis_check}
    overall: CheckStatus = "ok" if all(c.status == "ok" for c in checks.values()) else "unavailable"
    response.headers["Cache-Control"] = "no-store"
    if overall != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return envelope(Readiness(status=overall, checks=checks))
