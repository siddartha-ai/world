"""Helpers for connector tests: build a real provider against recorded or fixture responses."""

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest

from worldnexus.core.settings import Settings
from worldnexus.modules.sources import (
    BaseProvider,
    InMemoryHealthStore,
    InMemoryRateLimitBackend,
    RateLimiter,
    build_provider,
)

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"
# A fixed "now" just after the GDELT recording, so normalized timestamps are stable.
NOW = datetime(2026, 12, 18, 7, 30, tzinfo=UTC)

Handler = Callable[[httpx2.Request], httpx2.Response]


def fixture_bytes(slug: str, name: str) -> bytes:
    return (FIXTURES / slug / name).read_bytes()


def fixture_json(slug: str, name: str) -> Any:  # Any: decoded JSON
    return json.loads(fixture_bytes(slug, name))


async def _no_sleep(_: float) -> None:
    return None


@dataclass
class ConnectorHarness:
    settings: Settings
    health: InMemoryHealthStore = field(default_factory=InMemoryHealthStore)
    requests: list[httpx2.Request] = field(default_factory=list)
    now: datetime = NOW

    def build[P: BaseProvider[Any]](self, provider: type[P], handler: Handler) -> P:
        def recording(request: httpx2.Request) -> httpx2.Response:
            self.requests.append(request)
            return handler(request)

        return build_provider(
            provider,
            settings=self.settings,
            limiter=RateLimiter(InMemoryRateLimitBackend()),
            health=self.health,
            transport=httpx2.MockTransport(recording),
            sleep=_no_sleep,
            now=lambda: self.now,
        )


@pytest.fixture
def harness(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> Iterator[ConnectorHarness]:
    for slug in (
        "GDELT_EVENTS",
        "USGS_EARTHQUAKES",
        "OPEN_METEO",
        "NASA_ISS",
        "NOAA_AURORA",
        "OPEN_METEO_CURRENT",
    ):
        monkeypatch.setenv(f"PROVIDER_{slug}_ENABLED", "true")
    yield ConnectorHarness(settings=offline_settings)
