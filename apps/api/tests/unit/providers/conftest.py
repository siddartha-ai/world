"""Helpers for provider framework tests: a fake clock and mock transports."""

import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest

from tests.fixtures.mock_providers import MockKeyedProvider, MockOpenProvider
from worldnexus.core.settings import Settings
from worldnexus.modules.sources import (
    BaseProvider,
    InMemoryHealthStore,
    InMemoryRateLimitBackend,
    RateLimiter,
    build_provider,
)

_PROVIDER_PREFIXES = ("PROVIDER_FIXTURE_OPEN_", "PROVIDER_FIXTURE_KEYED_")


@dataclass
class FakeClock:
    """Time that only moves when something sleeps. Records every sleep."""

    start: datetime = datetime(2026, 1, 20, 12, 0, tzinfo=UTC)
    elapsed: float = 0.0
    sleeps: list[float] = field(default_factory=list)

    def time(self) -> float:
        return self.start.timestamp() + self.elapsed

    def now(self) -> datetime:
        return self.start + timedelta(seconds=self.elapsed)

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.elapsed += seconds


@dataclass
class Harness:
    """Everything a provider test needs, wired with fakes."""

    settings: Settings
    clock: FakeClock
    limiter: RateLimiter
    health: InMemoryHealthStore
    requests: list[httpx2.Request] = field(default_factory=list)

    def build[P: BaseProvider[Any]](
        self, provider: type[P], handler: Callable[[httpx2.Request], httpx2.Response]
    ) -> P:
        def recording(request: httpx2.Request) -> httpx2.Response:
            self.requests.append(request)
            return handler(request)

        return build_provider(
            provider,
            settings=self.settings,
            limiter=self.limiter,
            health=self.health,
            transport=httpx2.MockTransport(recording),
            sleep=self.clock.sleep,
            now=self.clock.now,
        )


@pytest.fixture(autouse=True)
def _clean_provider_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Provider settings come from the environment; start every test from none."""
    for key in list(os.environ):
        if key.upper().startswith(_PROVIDER_PREFIXES):
            monkeypatch.delenv(key)
    yield


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def harness(offline_settings: Settings, clock: FakeClock) -> Harness:
    settings = offline_settings.model_copy(
        update={"providers_default_max_retries": 3, "providers_backoff_base_seconds": 1.0}
    )
    return Harness(
        settings=settings,
        clock=clock,
        limiter=RateLimiter(InMemoryRateLimitBackend(clock.time), clock.time),
        health=InMemoryHealthStore(),
    )


__all__ = ["FakeClock", "Harness", "MockKeyedProvider", "MockOpenProvider"]
