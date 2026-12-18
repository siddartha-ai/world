"""Provider health: outcomes of real fetches, shared through Redis (ADR-0019).

Health is passive. It is recorded from the fetches providers make anyway;
the status endpoint never calls a provider, so looking at it spends no quota.
"""

from collections.abc import Iterable
from datetime import UTC, datetime
from enum import StrEnum
from typing import Final, Protocol

from pydantic import BaseModel, Field
from redis.asyncio import Redis
from redis.exceptions import RedisError
from redis.typing import EncodableT, FieldT

from worldnexus.modules.sources.providers.ratelimit import KEY_PREFIX

# Consecutive failed fetches after which a provider counts as down, not degraded.
DOWN_AFTER_FAILURES: Final = 3
_MAX_ERROR_MESSAGE: Final = 300


class HealthStatus(StrEnum):
    DISABLED = "disabled"  # PROVIDER_<SLUG>_ENABLED is not true
    NOT_CONFIGURED = "not_configured"  # a required credential is missing
    UNKNOWN = "unknown"  # enabled, but no fetch has been recorded yet
    HEALTHY = "healthy"  # the last fetch succeeded
    DEGRADED = "degraded"  # recent fetches failed, fewer than DOWN_AFTER_FAILURES in a row
    DOWN = "down"  # DOWN_AFTER_FAILURES or more failed fetches in a row
    RATE_LIMITED = "rate_limited"  # the provider asked us to wait (429), and the wait is not over


class HealthRecord(BaseModel):
    """What has been observed about a provider's fetches."""

    last_attempt_at: datetime | None = None
    last_success_at: datetime | None = None
    last_failure_at: datetime | None = None
    consecutive_failures: int = Field(default=0, ge=0)
    last_error_code: str | None = None
    last_error_message: str | None = None
    rate_limited_until: datetime | None = None


class HealthStoreUnavailableError(Exception):
    """The health store could not be read or written."""


class HealthStore(Protocol):
    async def record_success(self, provider: str, at: datetime) -> None: ...

    async def record_failure(
        self, provider: str, at: datetime, code: str, message: str
    ) -> None: ...

    async def record_rate_limited(self, provider: str, at: datetime, until: datetime) -> None: ...

    async def get_many(self, providers: Iterable[str]) -> dict[str, HealthRecord]: ...


def derive_status(
    *,
    enabled: bool,
    credentials_missing: bool,
    record: HealthRecord | None,
    now: datetime,
) -> HealthStatus:
    if not enabled:
        return HealthStatus.DISABLED
    if credentials_missing:
        return HealthStatus.NOT_CONFIGURED
    if record is None or record.last_attempt_at is None:
        if record is not None and record.rate_limited_until and record.rate_limited_until > now:
            return HealthStatus.RATE_LIMITED
        return HealthStatus.UNKNOWN
    if record.rate_limited_until is not None and record.rate_limited_until > now:
        return HealthStatus.RATE_LIMITED
    if record.consecutive_failures == 0:
        return HealthStatus.HEALTHY
    if record.consecutive_failures < DOWN_AFTER_FAILURES:
        return HealthStatus.DEGRADED
    return HealthStatus.DOWN


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


class RedisHealthStore:
    """One Redis hash per provider. Disposable: losing it resets health to ``unknown``."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    @staticmethod
    def _key(provider: str) -> str:
        return f"{KEY_PREFIX}:health:{provider}"

    async def record_success(self, provider: str, at: datetime) -> None:
        mapping: dict[FieldT, EncodableT] = {
            "last_attempt_at": _iso(at),
            "last_success_at": _iso(at),
            "consecutive_failures": "0",
        }
        try:
            await self._redis.hset(self._key(provider), mapping=mapping)
        except RedisError as exc:
            raise HealthStoreUnavailableError(type(exc).__name__) from exc

    async def record_failure(self, provider: str, at: datetime, code: str, message: str) -> None:
        key = self._key(provider)
        mapping: dict[FieldT, EncodableT] = {
            "last_attempt_at": _iso(at),
            "last_failure_at": _iso(at),
            "last_error_code": code,
            "last_error_message": message[:_MAX_ERROR_MESSAGE],
        }
        try:
            async with self._redis.pipeline(transaction=True) as pipe:
                pipe.hset(key, mapping=mapping)
                pipe.hincrby(key, "consecutive_failures", 1)
                await pipe.execute()
        except RedisError as exc:
            raise HealthStoreUnavailableError(type(exc).__name__) from exc

    async def record_rate_limited(self, provider: str, at: datetime, until: datetime) -> None:
        mapping: dict[FieldT, EncodableT] = {
            "last_error_code": "rate_limited",
            "last_error_message": "The provider asked us to slow down (HTTP 429).",
            "rate_limited_until": _iso(until),
        }
        try:
            await self._redis.hset(self._key(provider), mapping=mapping)
        except RedisError as exc:
            raise HealthStoreUnavailableError(type(exc).__name__) from exc

    async def get_many(self, providers: Iterable[str]) -> dict[str, HealthRecord]:
        names = list(providers)
        try:
            async with self._redis.pipeline(transaction=False) as pipe:
                for name in names:
                    pipe.hgetall(self._key(name))
                rows = await pipe.execute()
        except RedisError as exc:
            raise HealthStoreUnavailableError(type(exc).__name__) from exc
        result: dict[str, HealthRecord] = {}
        for name, row in zip(names, rows, strict=True):
            if row:
                decoded = {
                    (k.decode() if isinstance(k, bytes) else str(k)): (
                        v.decode() if isinstance(v, bytes) else str(v)
                    )
                    for k, v in row.items()
                }
                result[name] = HealthRecord.model_validate(decoded)
        return result


class InMemoryHealthStore:
    """Per-process health, for tests and single-process tools."""

    def __init__(self) -> None:
        self._records: dict[str, HealthRecord] = {}

    def _get(self, provider: str) -> HealthRecord:
        return self._records.get(provider, HealthRecord())

    async def record_success(self, provider: str, at: datetime) -> None:
        self._records[provider] = self._get(provider).model_copy(
            update={"last_attempt_at": at, "last_success_at": at, "consecutive_failures": 0}
        )

    async def record_failure(self, provider: str, at: datetime, code: str, message: str) -> None:
        current = self._get(provider)
        self._records[provider] = current.model_copy(
            update={
                "last_attempt_at": at,
                "last_failure_at": at,
                "last_error_code": code,
                "last_error_message": message[:_MAX_ERROR_MESSAGE],
                "consecutive_failures": current.consecutive_failures + 1,
            }
        )

    async def record_rate_limited(self, provider: str, at: datetime, until: datetime) -> None:
        self._records[provider] = self._get(provider).model_copy(
            update={
                "last_error_code": "rate_limited",
                "last_error_message": "The provider asked us to slow down (HTTP 429).",
                "rate_limited_until": until,
            }
        )

    async def get_many(self, providers: Iterable[str]) -> dict[str, HealthRecord]:
        return {name: self._records[name] for name in providers if name in self._records}
