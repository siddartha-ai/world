"""Per-client, per-minute request limits shared by routers (Redis counters).

A counter per scope, client IP and minute (``worldnexus:<scope>:rate:<ip>:<minute>``),
expiring after two minutes. If Redis is unavailable the limit is skipped and a
warning logged, so losing the limiter never takes an endpoint down.
"""

import logging
from datetime import datetime

from fastapi import Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from worldnexus.core.errors import AppError

logger = logging.getLogger(__name__)


class RateLimitedError(AppError):
    status_code = 429
    title = "Too Many Requests"
    code = "rate_limited"


async def check_rate(
    request: Request, redis: Redis, *, scope: str, limit: int, now: datetime, message: str
) -> None:
    """Raise RateLimitedError(message) once a client exceeds ``limit`` calls this minute;
    a limit of 0 turns the check off."""
    if limit <= 0:
        return
    client = request.client.host if request.client else "unknown"
    key = f"worldnexus:{scope}:rate:{client}:{now.strftime('%Y%m%d%H%M')}"
    try:
        async with redis.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, 120)
            count, _ = await pipe.execute()
    except RedisError:
        logger.warning("rate limiter unavailable", extra={"scope": scope})
        return
    if int(count) > limit:
        raise RateLimitedError(message)
