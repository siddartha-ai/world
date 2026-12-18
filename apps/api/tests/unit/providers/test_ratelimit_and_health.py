"""Request budgets and health derivation, with the in-memory backends."""

from datetime import timedelta

import pytest

from tests.unit.providers.conftest import FakeClock
from worldnexus.modules.sources import (
    HealthStatus,
    InMemoryHealthStore,
    InMemoryRateLimitBackend,
    RateLimiter,
    RateWindow,
)
from worldnexus.modules.sources.providers.health import (
    DOWN_AFTER_FAILURES,
    HealthRecord,
    derive_status,
)

pytestmark = pytest.mark.anyio

PER_MINUTE = RateWindow(requests=2, period_seconds=60)
PER_DAY = RateWindow(requests=3, period_seconds=86_400)


def _limiter(clock: FakeClock) -> RateLimiter:
    return RateLimiter(InMemoryRateLimitBackend(clock.time), clock.time)


async def test_window_grants_up_to_its_limit_then_reports_the_wait(clock: FakeClock) -> None:
    limiter = _limiter(clock)
    assert await limiter.acquire("p", [PER_MINUTE]) == 0
    assert await limiter.acquire("p", [PER_MINUTE]) == 0
    wait = await limiter.acquire("p", [PER_MINUTE])
    assert 0 < wait <= 60
    await clock.sleep(wait)
    assert await limiter.acquire("p", [PER_MINUTE]) == 0


async def test_every_window_must_have_room(clock: FakeClock) -> None:
    limiter = _limiter(clock)
    granted = 0
    for _ in range(10):
        if await limiter.acquire("p", [PER_MINUTE, PER_DAY]) == 0:
            granted += 1
        else:
            await clock.sleep(61)
    assert granted == PER_DAY.requests


async def test_budgets_are_per_provider(clock: FakeClock) -> None:
    limiter = _limiter(clock)
    for _ in range(2):
        await limiter.acquire("a", [PER_MINUTE])
    assert await limiter.acquire("a", [PER_MINUTE]) > 0
    assert await limiter.acquire("b", [PER_MINUTE]) == 0


async def test_cooldown_blocks_until_it_ends_and_only_extends(clock: FakeClock) -> None:
    limiter = _limiter(clock)
    await limiter.cool_down("p", 30)
    await limiter.cool_down("p", 5)  # shorter: ignored
    assert await limiter.acquire("p", [PER_MINUTE]) == pytest.approx(30)
    await clock.sleep(30)
    assert await limiter.cooldown_until("p") is None
    assert await limiter.acquire("p", [PER_MINUTE]) == 0


def _record(**values: object) -> HealthRecord:
    return HealthRecord.model_validate(values)


@pytest.mark.parametrize(
    ("enabled", "missing", "record", "expected"),
    [
        (False, False, None, HealthStatus.DISABLED),
        (True, True, None, HealthStatus.NOT_CONFIGURED),
        (True, False, None, HealthStatus.UNKNOWN),
        (True, False, {"last_attempt_at": "2026-01-20T11:00:00Z"}, HealthStatus.HEALTHY),
        (
            True,
            False,
            {"last_attempt_at": "2026-01-20T11:00:00Z", "consecutive_failures": 1},
            HealthStatus.DEGRADED,
        ),
        (
            True,
            False,
            {
                "last_attempt_at": "2026-01-20T11:00:00Z",
                "consecutive_failures": DOWN_AFTER_FAILURES,
            },
            HealthStatus.DOWN,
        ),
        (
            True,
            False,
            {
                "last_attempt_at": "2026-01-20T11:00:00Z",
                "rate_limited_until": "2026-01-20T12:05:00Z",
            },
            HealthStatus.RATE_LIMITED,
        ),
        (
            True,
            False,
            {
                "last_attempt_at": "2026-01-20T11:00:00Z",
                "rate_limited_until": "2026-01-20T11:55:00Z",
            },
            HealthStatus.HEALTHY,
        ),
    ],
)
def test_derive_status(
    clock: FakeClock,
    enabled: bool,
    missing: bool,
    record: dict[str, object] | None,
    expected: HealthStatus,
) -> None:
    status = derive_status(
        enabled=enabled,
        credentials_missing=missing,
        record=_record(**record) if record is not None else None,
        now=clock.now(),
    )
    assert status is expected


async def test_in_memory_health_store_tracks_consecutive_failures(clock: FakeClock) -> None:
    store = InMemoryHealthStore()
    await store.record_failure("p", clock.now(), "timeout", "slow")
    await store.record_failure("p", clock.now(), "http_error", "HTTP 503")
    (record,) = (await store.get_many(["p", "unknown"])).values()
    assert record.consecutive_failures == 2
    assert record.last_error_code == "http_error"

    await store.record_success("p", clock.now() + timedelta(minutes=1))
    record = (await store.get_many(["p"]))["p"]
    assert record.consecutive_failures == 0
    assert record.last_success_at == clock.now() + timedelta(minutes=1)
    assert record.last_error_code == "http_error"  # kept for history
