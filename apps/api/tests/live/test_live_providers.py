"""Optional live smoke tests: one real request to each provider. Skipped by default.

    pytest tests/live --run-live                     # check the real APIs still parse
    pytest tests/live --run-live --record-fixtures   # also save what they returned

They spend a request from each provider's budget, need outbound network
access to the provider hosts, never touch the database and run each provider
as configured by its PROVIDER_<SLUG>_* variables (enabled for the test).
Recordings land in tests/fixtures/<slug>/recorded/<UTC time>/ with a
``capture.json`` note and are replayed by tests/unit/connectors/test_recorded_contracts.py.
Review a recording before committing it.
"""

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx2
import pytest

from worldnexus.core.settings import Settings
from worldnexus.modules.events import event_providers
from worldnexus.modules.live import LIVE_LAYERS
from worldnexus.modules.news import news_providers
from worldnexus.modules.sources import (
    BaseProvider,
    FetchWindow,
    InMemoryHealthStore,
    InMemoryRateLimitBackend,
    RateLimiter,
    build_provider,
)

pytestmark = [pytest.mark.live, pytest.mark.anyio]

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


class RecordingTransport(httpx2.AsyncBaseTransport):
    """Passes requests to the network and keeps each response's bytes.

    Sends through a plain client rather than a bare transport, so proxy
    environment variables (HTTPS_PROXY, NO_PROXY) apply as they do for the
    providers' own client.
    """

    def __init__(self, secret_params: set[str]) -> None:
        self._inner = httpx2.AsyncClient(follow_redirects=False)
        self._secret_params = secret_params
        self.captures: list[dict[str, Any]] = []

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        response = await self._inner.send(request)
        body = await response.aread()
        self.captures.append(
            {
                "method": request.method,
                "url": self._public_url(str(request.url)),
                "status": response.status_code,
                "content_type": response.headers.get("content-type"),
                "body": body,
            }
        )
        # The client already decoded the body, so drop the encoding headers.
        headers = [
            (name, value)
            for name, value in response.headers.multi_items()
            if name.lower() not in {"content-encoding", "content-length", "transfer-encoding"}
        ]
        return httpx2.Response(response.status_code, headers=headers, content=body, request=request)

    def _public_url(self, url: str) -> str:
        parts = urlsplit(url)
        query = [(k, v) for k, v in parse_qsl(parts.query) if k not in self._secret_params]
        return urlunsplit(parts._replace(query=urlencode(query)))

    async def aclose(self) -> None:
        await self._inner.aclose()


def _record(slug: str, transport: RecordingTransport, captured_at: datetime) -> Path:
    folder = FIXTURES / slug / "recorded" / captured_at.strftime("%Y%m%dT%H%M%SZ")
    folder.mkdir(parents=True, exist_ok=False)
    prefix = f"PROVIDER_{slug.upper().replace('-', '_')}_"
    responses = []
    for index, capture in enumerate(transport.captures, start=1):
        name = f"{index:03d}.body"
        body: bytes = capture.pop("body")
        (folder / name).write_bytes(body)
        responses.append(
            {
                **capture,
                "file": name,
                "bytes": len(body),
                "sha256": hashlib.sha256(body).hexdigest(),
            }
        )
    note = {
        "provider": slug,
        "captured_at": captured_at.isoformat(),
        "note": "Recorded real responses (ADR-0010) by tests/live --record-fixtures.",
        # Settings that shape the requests, so a replay asks for the same thing. No keys.
        "env": {
            key: value
            for key, value in sorted(os.environ.items())
            if key.startswith(prefix) and not key.endswith("_API_KEY")
        },
        "responses": responses,
    }
    (folder / "capture.json").write_text(json.dumps(note, indent=2) + "\n")
    return folder


PROVIDERS: list[type[BaseProvider[Any]]] = [
    *event_providers(),
    *news_providers(),
    *(layer.provider for layer in LIVE_LAYERS),
]


@pytest.mark.parametrize("provider", PROVIDERS, ids=lambda p: p.metadata.slug)
async def test_provider_answers_and_parses(
    provider: type[BaseProvider[Any]],
    offline_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> None:
    metadata = provider.metadata
    monkeypatch.setenv(f"{metadata.env_prefix}ENABLED", "true")
    if request.config.getoption("--record-fixtures") and metadata.slug == "gdelt-events":
        # The optional article file is several MB; fixtures/gdelt-events has an excerpt.
        monkeypatch.setenv("PROVIDER_GDELT_EVENTS_HEADLINES", "false")
        monkeypatch.setenv("PROVIDER_GDELT_EVENTS_VIDEO_LINKS", "false")
    secret = {metadata.auth.name} if metadata.auth.name else set()
    transport = RecordingTransport(secret)
    instance = build_provider(
        provider,
        settings=offline_settings,
        limiter=RateLimiter(InMemoryRateLimitBackend()),
        health=InMemoryHealthStore(),
        transport=transport,
    )
    captured_at = datetime.now(UTC)
    async with instance:
        result = await instance.collect(FetchWindow())

    # These answer with megabytes; their fixture folders hold reviewed excerpts.
    too_large = {"cisa-kev", "gdacs-alerts", "gdelt-articles", "nvd-cves", "nws-alerts"}
    if request.config.getoption("--record-fixtures") and metadata.slug not in too_large:
        _record(metadata.slug, transport, captured_at)
    # The real response parsed. Empty is allowed (nothing happened); nothing is invented.
    assert result.rejected == [], [r.issues for r in result.rejected][:5]
    assert len(result.normalized) == len(result.records)
