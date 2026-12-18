"""Injected database sessions and Redis clients reach the real services."""

import pytest
from fastapi import FastAPI
from sqlalchemy import text

from tests.conftest import api_client
from worldnexus.api.dependencies import DbSessionDep, RedisDep
from worldnexus.core.settings import Settings
from worldnexus.main import create_app

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


def _app_with_probe_routes(settings: Settings) -> FastAPI:
    """The real app plus routes that exist only in this test."""
    app = create_app(settings)

    @app.get("/test/db")
    async def db_probe(session: DbSessionDep) -> dict[str, str]:
        result = await session.execute(text("SELECT PostGIS_Lib_Version()"))
        return {"postgis": str(result.scalar_one())}

    @app.get("/test/redis")
    async def redis_probe(redis: RedisDep) -> dict[str, str]:
        key = "worldnexus:test:dependency-probe"
        await redis.set(key, "round-trip", ex=10)
        value = await redis.get(key)
        await redis.delete(key)
        return {"value": value.decode() if isinstance(value, bytes) else str(value)}

    return app


async def test_db_session_dependency_queries_postgis(settings: Settings) -> None:
    async with api_client(_app_with_probe_routes(settings)) as client:
        response = await client.get("/test/db")

    assert response.status_code == 200
    assert response.json()["postgis"].startswith("3.")


async def test_redis_dependency_round_trips_a_value(settings: Settings) -> None:
    async with api_client(_app_with_probe_routes(settings)) as client:
        response = await client.get("/test/redis")

    assert response.status_code == 200
    assert response.json() == {"value": "round-trip"}
