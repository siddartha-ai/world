"""Client-side request budgets per provider (ADR-0019).

Providers publish limits as "N requests per period". Each limit becomes a
fixed window counter; a request may go out only when every window has room.
Counters live in Redis so all API and worker processes share one budget
(ARCHITECTURE.md §5.4). A provider's ``429 Retry-After`` sets a cooldown that
every process honours too.

Windows are checked one after another, so a request refused by a later window
has still used a slot in the earlier ones. That errs on the side of sending
fewer requests, which is the side to err on with someone else's API.
"""

import math
import time
from collections.abc import Callable, Sequence
from typing import Final, Protocol

from redis.asyncio import Redis

from worldnexus.modules.sources.providers.metadata import RateWindow

KEY_PREFIX: Final = "worldnexus:providers"


class RateLimitBackend(Protocol):
    async def hit(self, key: str, ttl_seconds: int) -> int:
        """Increment the counter ``key`` (created with ``ttl_seconds``) and return it."""
        ...

    async def get_cooldown(self, provider: str) -> float | None:
        """Unix time until which ``provider`` must not be called, if any."""
        ...

    async def set_cooldown(self, provider: str, until: float, ttl_seconds: int) -> None: ...


class RateLimiter:
    """Grants or refuses one request at a time against a provider's windows."""

    def __init__(self, backend: RateLimitBackend, clock: Callable[[], float] = time.time) -> None:
        self._backend = backend
        self._clock = clock

    async def acquire(self, provider: str, windows: Sequence[RateWindow]) -> float:
        """Take one request slot. Returns 0 when granted, else seconds until a slot may free up."""
        now = self._clock()
        cooldown = await self._backend.get_cooldown(provider)
        if cooldown is not None and cooldown > now:
            return cooldown - now
        for window in sorted(windows, key=lambda w: w.period_seconds):
            index = math.floor(now / window.period_seconds)
            key = f"{provider}:{window.period_seconds}:{index}"
            count = await self._backend.hit(key, window.period_seconds + 1)
            if count > window.requests:
                return (index + 1) * window.period_seconds - now
        return 0.0

    async def cool_down(self, provider: str, seconds: float) -> None:
        """Stop every process calling ``provider`` for ``seconds`` (from a 429 Retry-After)."""
        if seconds <= 0:
            return
        until = self._clock() + seconds
        current = await self._backend.get_cooldown(provider)
        if current is None or until > current:
            await self._backend.set_cooldown(provider, until, math.ceil(seconds) + 1)

    async def cooldown_until(self, provider: str) -> float | None:
        until = await self._backend.get_cooldown(provider)
        return until if until is not None and until > self._clock() else None


class RedisRateLimitBackend:
    """Shared counters in Redis. Keys expire on their own; losing them only resets budgets."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def hit(self, key: str, ttl_seconds: int) -> int:
        full_key = f"{KEY_PREFIX}:ratelimit:{key}"
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incr(full_key)
            pipe.expire(full_key, ttl_seconds, nx=True)
            count, _ = await pipe.execute()
        return int(count)

    async def get_cooldown(self, provider: str) -> float | None:
        value = await self._redis.get(f"{KEY_PREFIX}:cooldown:{provider}")
        return float(value) if value is not None else None

    async def set_cooldown(self, provider: str, until: float, ttl_seconds: int) -> None:
        await self._redis.set(f"{KEY_PREFIX}:cooldown:{provider}", repr(until), ex=ttl_seconds)


class InMemoryRateLimitBackend:
    """Per-process counters, for tests and single-process tools. Expired keys are pruned lazily."""

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._counters: dict[str, tuple[int, float]] = {}
        self._cooldowns: dict[str, float] = {}

    async def hit(self, key: str, ttl_seconds: int) -> int:
        now = self._clock()
        count, expires = self._counters.get(key, (0, now + ttl_seconds))
        if expires <= now:
            count, expires = 0, now + ttl_seconds
        self._counters[key] = (count + 1, expires)
        if len(self._counters) > 10_000:
            self._counters = {k: v for k, v in self._counters.items() if v[1] > now}
        return count + 1

    async def get_cooldown(self, provider: str) -> float | None:
        return self._cooldowns.get(provider)

    async def set_cooldown(self, provider: str, until: float, ttl_seconds: int) -> None:
        self._cooldowns[provider] = until
