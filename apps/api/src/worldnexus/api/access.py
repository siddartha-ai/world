"""Public API access: optional API keys and per-client rate limits (ADR-0034).

Applied to every ``/api/v1`` route except health. A request without
``X-API-Key`` is limited per client IP; one with a valid key is limited per key
(its own limit, or ``API_KEY_RATE_LIMIT_PER_MINUTE``). An invalid or revoked key
is a 401, never a silent fall-back to anonymous access, and it counts against
the client IP's anonymous limit, so sending made-up keys cannot bypass the limit
(security audit 2026-12, finding WN-SEC-02).

Every limited response carries ``RateLimit-Limit``, ``RateLimit-Remaining`` and
``RateLimit-Reset`` (seconds until the window resets); a 429 adds ``Retry-After``.
Counters are fixed one-minute windows in Redis. If Redis is unavailable the limit
is skipped and a warning logged, so losing the limiter never takes the API down.

The caller's label (``anonymous`` or ``key:<prefix>``, never an IP address) is
kept on ``request.state.client_label`` for the access log and usage counters.
"""

import logging
from datetime import UTC, datetime
from typing import Annotated, Final

from fastapi import Header, Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from worldnexus.api.dependencies import DbSessionDep, RedisDep, SettingsDep
from worldnexus.api.rate_limit import RateLimitedError
from worldnexus.modules.identity import InvalidApiKeyError, authenticate_api_key

logger = logging.getLogger(__name__)

ANONYMOUS: Final = "anonymous"
_WINDOW_SECONDS: Final = 60


async def enforce_access(
    request: Request,
    session: DbSessionDep,
    redis: RedisDep,
    settings: SettingsDep,
    x_api_key: Annotated[
        str | None,
        Header(
            max_length=200,
            description="Optional API key (higher rate limit, usage reported per key)",
        ),
    ] = None,
) -> None:
    ip_bucket = f"ip:{request.client.host if request.client else 'unknown'}"
    if x_api_key:
        try:
            client = await authenticate_api_key(session, x_api_key)
        except InvalidApiKeyError:
            request.state.client_label = ANONYMOUS
            limit = settings.public_api_rate_limit_per_minute
            if limit > 0:
                await _count(redis, ip_bucket, limit)  # raises 429 once over the limit
            raise
        label = f"key:{client.prefix}"
        limit = (
            client.rate_limit_per_minute
            if client.rate_limit_per_minute is not None
            else settings.api_key_rate_limit_per_minute
        )
        bucket = label
    else:
        label = ANONYMOUS
        limit = settings.public_api_rate_limit_per_minute
        bucket = ip_bucket
    request.state.client_label = label
    if limit <= 0:
        return
    headers = await _count(redis, bucket, limit)
    if headers is not None:
        # The request middleware copies these onto the response, streamed ones included.
        request.state.rate_limit_headers = headers


async def _count(redis: Redis, bucket: str, limit: int) -> dict[str, str] | None:
    """Count one request in ``bucket``'s current window. Raises 429 over ``limit``;
    returns the RateLimit headers, or None when Redis is unavailable (fail open)."""
    now = datetime.now(UTC)
    reset = _WINDOW_SECONDS - now.second
    key = f"worldnexus:api:rate:{bucket}:{now.strftime('%Y%m%d%H%M')}"
    try:
        async with redis.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, 2 * _WINDOW_SECONDS)
            count, _ = await pipe.execute()
    except RedisError:
        logger.warning("public API rate limiter unavailable")
        return None
    headers = {
        "RateLimit-Limit": str(limit),
        "RateLimit-Remaining": str(max(limit - int(count), 0)),
        "RateLimit-Reset": str(reset),
    }
    if int(count) > limit:
        raise RateLimitedError(
            f"Rate limit of {limit} requests a minute exceeded; retry in {reset} seconds.",
            headers={**headers, "Retry-After": str(reset)},
        )
    return headers
