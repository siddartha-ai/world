"""Operator view of public API usage (ADR-0034): ``GET /api/v1/admin/usage``."""

from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field
from redis.exceptions import RedisError

from worldnexus.api.admin import require_admin
from worldnexus.api.dependencies import DbSessionDep, RedisDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.api.usage import read_usage
from worldnexus.core.errors import AppError
from worldnexus.modules.identity import api_key_names

router = APIRouter(prefix="/admin/usage", tags=["admin"], dependencies=[Depends(require_admin)])


class UsageUnavailableError(AppError):
    status_code = 503
    title = "Service Unavailable"
    code = "usage_unavailable"


class ClientUsage(BaseModel):
    client: str = Field(description="`anonymous` or `key:<prefix>`")
    name: str | None = Field(description="The API key's name, for keys")
    requests: int


class RouteUsage(BaseModel):
    route: str = Field(description="Method and route template")
    requests: int


class DayUsageOut(BaseModel):
    day: date
    requests: int
    rate_limited: int = Field(description="Requests answered 429")
    errors: int = Field(description="Requests answered 5xx")
    by_status: dict[str, int]
    clients: list[ClientUsage]
    routes: list[RouteUsage]


@router.get("", summary="Public API usage per day")
async def get_usage(
    session: DbSessionDep,
    redis: RedisDep,
    response: Response,
    days: Annotated[int, Query(ge=1, le=31, description="UTC days, ending today")] = 7,
) -> ApiResponse[list[DayUsageOut]]:
    """Requests per UTC day by client (anonymous or API key), route template and
    status, newest day first. Counters are kept 40 days; health checks are not
    counted. No IP addresses are stored."""
    response.headers["Cache-Control"] = "no-store"
    try:
        usage = await read_usage(redis, today=datetime.now(UTC).date(), days=days)
    except RedisError as exc:
        raise UsageUnavailableError(detail="Usage counters are unavailable.") from exc
    prefixes = sorted(
        {c.removeprefix("key:") for day in usage for c in day.by_client if c.startswith("key:")}
    )
    names = await api_key_names(session, prefixes)
    return envelope(
        [
            DayUsageOut(
                day=day.day,
                requests=day.total,
                rate_limited=day.by_status.get(429, 0),
                errors=sum(n for status, n in day.by_status.items() if status >= 500),
                by_status={str(status): n for status, n in sorted(day.by_status.items())},
                clients=[
                    ClientUsage(
                        client=client,
                        name=names.get(client.removeprefix("key:"))
                        if client.startswith("key:")
                        else None,
                        requests=n,
                    )
                    for client, n in day.by_client.most_common()
                ],
                routes=[RouteUsage(route=r, requests=n) for r, n in day.by_route.most_common()],
            )
            for day in usage
        ]
    )
