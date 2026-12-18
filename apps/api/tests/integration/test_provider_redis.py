"""Provider budgets and health shared through the real Redis from docker compose."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from redis.asyncio import Redis

from worldnexus.core.redis import create_redis_client
from worldnexus.core.settings import Settings
from worldnexus.modules.sources import (
    RateLimiter,
    RateWindow,
    RedisHealthStore,
    RedisRateLimitBackend,
)
from worldnexus.modules.sources.providers.ratelimit import KEY_PREFIX

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
async def redis(settings: Settings) -> AsyncIterator[Redis]:
    client = create_redis_client(settings)
    try:
        yield client
    finally:
        await client.aclose()


@pytest.fixture
async def slug(redis: Redis) -> AsyncIterator[str]:
    """A provider slug unique to this test; its keys are removed afterwards."""
    name = f"fixture-{uuid.uuid4().hex[:12]}"
    yield name
    keys = [key async for key in redis.scan_iter(match=f"{KEY_PREFIX}:*{name}*")]
    if keys:
        await redis.delete(*keys)


async def test_budget_is_shared_between_limiter_instances(redis: Redis, slug: str) -> None:
    window = RateWindow(requests=3, period_seconds=3600)
    # Two limiters stand for two processes (an API process and a worker).
    first = RateLimiter(RedisRateLimitBackend(redis))
    second = RateLimiter(RedisRateLimitBackend(redis))

    results = [await limiter.acquire(slug, [window]) for limiter in (first, second, first, second)]

    assert results[:3] == [0, 0, 0]
    assert 0 < results[3] <= 3600
    ttls = [
        await redis.ttl(key)
        async for key in redis.scan_iter(match=f"{KEY_PREFIX}:ratelimit:{slug}:*")
    ]
    assert ttls
    assert all(0 < ttl <= 3601 for ttl in ttls)


async def test_cooldown_is_seen_by_every_limiter(redis: Redis, slug: str) -> None:
    window = RateWindow(requests=100, period_seconds=60)
    await RateLimiter(RedisRateLimitBackend(redis)).cool_down(slug, 120)

    wait = await RateLimiter(RedisRateLimitBackend(redis)).acquire(slug, [window])

    assert 110 < wait <= 120


async def test_health_round_trip(redis: Redis, slug: str) -> None:
    store = RedisHealthStore(redis)
    at = datetime(2026, 1, 20, 12, 0, tzinfo=UTC)

    await store.record_failure(slug, at, "timeout", "no response")
    await store.record_failure(slug, at + timedelta(minutes=1), "http_error", "HTTP 503")
    record = (await store.get_many([slug, f"{slug}-none"]))[slug]
    assert record.consecutive_failures == 2
    assert record.last_error_code == "http_error"
    assert record.last_failure_at == at + timedelta(minutes=1)

    await store.record_rate_limited(slug, at, at + timedelta(minutes=10))
    await store.record_success(slug, at + timedelta(minutes=2))
    record = (await store.get_many([slug]))[slug]
    assert record.consecutive_failures == 0
    assert record.last_success_at == at + timedelta(minutes=2)
    assert record.rate_limited_until == at + timedelta(minutes=10)
    assert await store.get_many([f"{slug}-none"]) == {}
