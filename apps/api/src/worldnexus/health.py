"""Liveness and readiness endpoints (ARCHITECTURE.md section 4.3)."""

import asyncio
from collections.abc import Awaitable
from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel

from worldnexus.core.redis import ping_redis
from worldnexus.db import ping_database

CheckStatus = Literal["ok", "unavailable"]

_CHECK_TIMEOUT_SECONDS = 3.0

router = APIRouter(prefix="/health", tags=["health"])


class LiveResponse(BaseModel):
    status: Literal["ok"]


class ReadyResponse(BaseModel):
    status: CheckStatus
    checks: dict[str, CheckStatus]


async def _check(probe: Awaitable[bool]) -> CheckStatus:
    try:
        healthy = await asyncio.wait_for(probe, timeout=_CHECK_TIMEOUT_SECONDS)
    except Exception:  # any failure (timeout, refused, auth) means "not ready"
        return "unavailable"
    return "ok" if healthy else "unavailable"


@router.get("/live")
async def live() -> LiveResponse:
    """The process is up and serving requests."""
    return LiveResponse(status="ok")


@router.get(
    "/ready",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadyResponse}},
)
async def ready(request: Request, response: Response) -> ReadyResponse:
    """PostgreSQL and Redis are both reachable."""
    database, redis = await asyncio.gather(
        _check(ping_database(request.app.state.db_engine)),
        _check(ping_redis(request.app.state.redis)),
    )
    checks: dict[str, CheckStatus] = {"database": database, "redis": redis}
    overall: CheckStatus = "ok" if all(v == "ok" for v in checks.values()) else "unavailable"
    if overall != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadyResponse(status=overall, checks=checks)
