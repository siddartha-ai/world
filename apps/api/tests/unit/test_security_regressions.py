"""Regression tests for the 2026-12 security audit (docs/security/audit-2026-12.md).

Each test names the finding it guards. Integration-level regressions (rate limits
with real Redis and PostgreSQL) live in tests/integration/db/test_public_api.py.
"""

import time
from collections.abc import AsyncIterator

import pytest

from tests.conftest import api_client
from worldnexus.core.settings import Settings
from worldnexus.main import create_app
from worldnexus.modules.analysis.statement_rules import attribution, key_statements


@pytest.mark.parametrize(
    "hostile",
    ["A" * 20000 + " x", "A'" * 10000 + " x", "Ab" * 10000 + "1", ("Big " * 5000) + "x"],
)
def test_wn_sec_01_attribution_regex_is_linear_on_untrusted_text(hostile: str) -> None:
    """WN-SEC-01: a run of capitals made the attribution regex backtrack
    exponentially (40 characters took seconds), stalling the analysis worker. The first
    fix was still quadratic (a second for 5,000 capitals), hence the longer input here."""
    started = time.perf_counter()
    attribution(hostile)
    key_statements(hostile)
    assert time.perf_counter() - started < 1.0


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Officials said 12 people were hurt.", "Officials"),
        ("The Red Cross said aid was on its way.", "The Red Cross"),
        (
            "Damage was limited, according to the U.S. Geological Survey.",
            "the U.S. Geological Survey.",
        ),
        ("Water levels rose overnight.", None),
    ],
)
def test_wn_sec_01_attribution_still_finds_speakers(text: str, expected: str | None) -> None:
    assert attribution(text) == expected


@pytest.mark.anyio
async def test_wn_sec_03_oversized_request_bodies_are_refused(offline_settings: Settings) -> None:
    """WN-SEC-03: request bodies had no size limit; FastAPI reads JSON bodies whole."""
    settings = offline_settings.model_copy(update={"max_request_body_bytes": 2048})
    async with api_client(create_app(settings)) as client:
        declared = await client.post("/api/v1/scenarios/run", content=b"{" + b" " * 4096 + b"}")

        async def chunks() -> AsyncIterator[bytes]:
            for _ in range(8):
                yield b" " * 1024

        streamed = await client.post(
            "/api/v1/scenarios/run", content=chunks(), headers={"Content-Type": "application/json"}
        )
        small = await client.post("/api/v1/scenarios/run", json={})
    assert declared.status_code == 413
    assert declared.headers["content-type"].startswith("application/problem+json")
    assert declared.json()["code"] == "content_too_large"
    assert declared.headers["X-Request-ID"]
    assert streamed.status_code == 413
    assert small.status_code != 413


@pytest.mark.anyio
async def test_wn_sec_04_responses_forbid_content_sniffing(offline_settings: Settings) -> None:
    """WN-SEC-04: API responses carry nosniff and no-referrer."""
    async with api_client(create_app(offline_settings)) as client:
        response = await client.get("/api/v1/health")
        missing = await client.get("/api/v1/nope")
    for answer in (response, missing):
        assert answer.headers["X-Content-Type-Options"] == "nosniff"
        assert answer.headers["Referrer-Policy"] == "no-referrer"
