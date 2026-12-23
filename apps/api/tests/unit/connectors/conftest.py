"""Helpers for connector tests: build a real provider against recorded or fixture responses."""

import hashlib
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


def recorded_headlines(request: httpx2.Request) -> httpx2.Response:
    """GDELT's bucket with one Global Knowledge Graph file, the recorded excerpt."""
    content = fixture_bytes("gdelt-articles", "20261218073000.gkg.excerpt.csv.zip")
    name = "20261218073000.gkg.csv.zip"
    if request.url.path.endswith("/lastupdate.txt"):
        digest = hashlib.md5(content, usedforsecurity=False).hexdigest()
        line = f"{len(content)} {digest} http://data.gdeltproject.org/gdeltv2/{name}\n"
        return httpx2.Response(200, content=line.encode())
    if request.url.path.endswith(f"/{name}"):
        return httpx2.Response(200, content=content)
    return httpx2.Response(404)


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
        "CISA_KEV",
        "GDELT_ARTICLES",
        "GDACS_ALERTS",
        "NWS_ALERTS",
        "NVD_CVES",
        "NASA_ISS",
        "NOAA_AURORA",
        "OPEN_METEO_CURRENT",
    ):
        monkeypatch.setenv(f"PROVIDER_{slug}_ENABLED", "true")
    yield ConnectorHarness(settings=offline_settings)
