"""Resilience: how the API behaves when a backing service fails or there is no data.

The scenarios from the testing strategy (docs/testing.md, "Resilience") that are
about the HTTP API live here; the ingestion and LLM ones are in the pipeline and
LLM test modules the strategy lists. Services are made unavailable by pointing
the settings at a closed local port, never by mocking the client libraries.
"""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx2
import pytest
from fastapi import APIRouter, FastAPI
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import api_client
from worldnexus.api.dependencies import get_db_session
from worldnexus.core.settings import Settings
from worldnexus.main import create_app

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

# Nothing listens on port 1; the credentials are placeholders, not secrets.
UNREACHABLE_DATABASE = "postgresql+psycopg://placeholder:placeholder@127.0.0.1:1/unreachable"
UNREACHABLE_REDIS = "redis://127.0.0.1:1/0"

READ_ENDPOINTS = (
    "/api/v1/events",
    "/api/v1/events/points",
    "/api/v1/earthquakes",
    "/api/v1/news",
    "/api/v1/countries/activity",
)


def _with_session(app: FastAPI, session: AsyncSession) -> FastAPI:
    async def _test_session() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_db_session] = _test_session
    return app


# --- database unavailable ------------------------------------------------------------


@pytest.mark.parametrize("path", READ_ENDPOINTS)
async def test_database_unavailable_is_a_503_problem_with_retry_after(path: str) -> None:
    settings = Settings().model_copy(update={"database_url": UNREACHABLE_DATABASE})
    async with api_client(create_app(settings)) as client:
        response = await client.get(path)

    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.headers["retry-after"] == "30"
    body = response.json()
    assert body["code"] == "database_unavailable"
    assert body["request_id"] == response.headers["x-request-id"]
    # The driver's message names the host and user; none of it reaches the client.
    assert "127.0.0.1" not in response.text
    assert "placeholder" not in response.text


async def test_database_unavailable_leaves_health_and_providers_answering() -> None:
    settings = Settings().model_copy(update={"database_url": UNREACHABLE_DATABASE})
    async with api_client(create_app(settings)) as client:
        live = await client.get("/api/v1/health")
        ready = await client.get("/api/v1/health/ready")
        providers = await client.get("/api/v1/providers")

    assert live.status_code == 200
    assert ready.status_code == 503
    assert ready.json()["data"]["checks"]["database"]["status"] == "unavailable"
    assert providers.status_code == 200


# --- Redis unavailable ---------------------------------------------------------------


async def test_redis_unavailable_keeps_reads_working_and_rate_limits_fail_open(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Limits on: with Redis gone they cannot be counted, so requests are let through
    # (logged) rather than refused; the database is still the source of truth.
    monkeypatch.setenv("PUBLIC_API_RATE_LIMIT_PER_MINUTE", "1")
    settings = Settings().model_copy(update={"redis_url": UNREACHABLE_REDIS})
    async with api_client(_with_session(create_app(settings), session)) as client:
        statuses = [(await client.get("/api/v1/events")).status_code for _ in range(3)]
        providers = await client.get("/api/v1/providers")
        ready = await client.get("/api/v1/health/ready")

    assert statuses == [200, 200, 200]
    # Provider health lives only in Redis: say it cannot be read, don't guess it.
    assert providers.status_code == 503
    assert providers.json()["code"] == "provider_health_unavailable"
    assert ready.status_code == 503
    assert ready.json()["data"]["checks"]["redis"]["status"] == "unavailable"


async def test_redis_failing_inside_a_request_is_a_503_problem() -> None:
    app = create_app(Settings())
    router = APIRouter()

    @router.get("/api/v1/fixture-needs-redis")
    async def needs_redis() -> None:
        raise RedisConnectionError("Error 111 connecting to 127.0.0.1:1")

    app.include_router(router)
    async with api_client(app) as client:
        response = await client.get("/api/v1/fixture-needs-redis")

    assert response.status_code == 503
    assert response.json()["code"] == "cache_unavailable"
    assert response.headers["retry-after"] == "30"
    assert "127.0.0.1" not in response.text


# --- empty event feed ----------------------------------------------------------------


async def test_an_empty_database_gives_empty_results_not_errors(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    for path in READ_ENDPOINTS:
        response = await db_api_client.get(path)
        assert response.status_code == 200, path

    events = (await db_api_client.get("/api/v1/events")).json()["data"]
    assert events["items"] == []
    assert events["page"]["next_cursor"] is None
    points = (await db_api_client.get("/api/v1/events/points")).json()["data"]
    assert (points["type"], points["features"], points["total"]) == ("FeatureCollection", [], 0)
    quakes = (await db_api_client.get("/api/v1/earthquakes")).json()["data"]
    assert quakes["items"] == [] and quakes["sources"] == []

    end = datetime.now(UTC)
    timeline = await db_api_client.get(
        "/api/v1/events/timeline",
        params={"start": (end - timedelta(days=1)).isoformat(), "end": end.isoformat()},
    )
    assert timeline.status_code == 200
    buckets = timeline.json()["data"]["buckets"]
    assert buckets and all(bucket["total"] == 0 for bucket in buckets)

    profile = await db_api_client.get("/api/v1/countries/FR/profile")
    assert profile.status_code == 200

    answer = await db_api_client.post(
        "/api/v1/analysis/ask", json={"question": "What major events are affecting France?"}
    )
    assert answer.status_code == 200
    data = answer.json()["data"]
    assert data["mode"] == "no_evidence"
    assert data["citations"] == []
    assert data["insufficient_evidence"] is True
