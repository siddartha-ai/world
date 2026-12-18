"""Readiness against the real PostGIS and Redis from docker compose."""

import pytest

from tests.conftest import api_client
from worldnexus.core.settings import Settings
from worldnexus.main import create_app

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_ready_when_database_and_redis_are_reachable(settings: Settings) -> None:
    async with api_client(create_app(settings)) as client:
        response = await client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    data = response.json()["data"]
    assert data["status"] == "ok"
    assert {name: check["status"] for name, check in data["checks"].items()} == {
        "database": "ok",
        "redis": "ok",
    }
    assert all(check["latency_ms"] >= 0 for check in data["checks"].values())


async def test_not_ready_when_redis_is_unreachable(settings: Settings) -> None:
    broken = settings.model_copy(update={"redis_url": "redis://127.0.0.1:1/0"})
    async with api_client(create_app(broken)) as client:
        response = await client.get("/api/v1/health/ready")

    assert response.status_code == 503
    data = response.json()["data"]
    assert data["status"] == "unavailable"
    assert data["checks"]["database"]["status"] == "ok"
    assert data["checks"]["redis"]["status"] == "unavailable"


async def test_not_ready_when_database_is_unreachable(settings: Settings) -> None:
    broken = settings.model_copy(
        update={"database_url": "postgresql+psycopg://user:placeholder@127.0.0.1:1/db"}
    )
    async with api_client(create_app(broken)) as client:
        response = await client.get("/api/v1/health/ready")

    assert response.status_code == 503
    data = response.json()["data"]
    assert data["status"] == "unavailable"
    assert data["checks"]["database"]["status"] == "unavailable"
    assert data["checks"]["redis"]["status"] == "ok"
