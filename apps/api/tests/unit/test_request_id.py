"""Request ID middleware."""

import logging
import re

import pytest

from tests.conftest import api_client
from worldnexus.api.middleware import resolve_request_id
from worldnexus.core.settings import Settings
from worldnexus.main import create_app

pytestmark = pytest.mark.anyio


async def test_generates_request_id_when_none_sent(offline_settings: Settings) -> None:
    async with api_client(create_app(offline_settings)) as client:
        first = await client.get("/api/v1/health")
        second = await client.get("/api/v1/health")

    assert re.fullmatch(r"[0-9a-f]{32}", first.headers["x-request-id"])
    assert first.headers["x-request-id"] != second.headers["x-request-id"]


async def test_echoes_well_formed_incoming_request_id(offline_settings: Settings) -> None:
    async with api_client(create_app(offline_settings)) as client:
        response = await client.get("/api/v1/health", headers={"X-Request-ID": "trace-abc.123_x"})

    assert response.headers["x-request-id"] == "trace-abc.123_x"
    assert response.json()["meta"]["request_id"] == "trace-abc.123_x"


@pytest.mark.parametrize(
    "incoming",
    ["", "has space", "x" * 129, "line\nbreak", "<script>", "ünïcode"],
)
def test_replaces_malformed_incoming_request_id(incoming: str) -> None:
    resolved = resolve_request_id(incoming)
    assert resolved != incoming
    assert re.fullmatch(r"[0-9a-f]{32}", resolved)


async def test_writes_one_access_record_per_request(
    offline_settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="worldnexus.access"):
        async with api_client(create_app(offline_settings)) as client:
            response = await client.get("/api/v1/health?token=secret-value")

    records = [r for r in caplog.records if r.name == "worldnexus.access"]
    assert len(records) == 1
    fields = records[0].fields  # type: ignore[attr-defined]  # set via extra=
    assert fields["method"] == "GET"
    assert fields["path"] == "/api/v1/health"  # no query string: it can carry tokens
    assert fields["status"] == 200
    assert fields["duration_ms"] >= 0
    # (The test client logs the full URL itself, so check only our records.)
    assert all(
        "secret-value" not in str(r.__dict__)
        for r in caplog.records
        if r.name.startswith("worldnexus")
    )
    assert response.status_code == 200
