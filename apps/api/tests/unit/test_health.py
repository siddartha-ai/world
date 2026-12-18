"""Liveness must answer without any backing service."""

import pytest

from tests.conftest import api_client
from worldnexus import __version__
from worldnexus.core.settings import Settings
from worldnexus.main import create_app

pytestmark = pytest.mark.anyio


async def test_health_returns_ok_without_backing_services(offline_settings: Settings) -> None:
    async with api_client(create_app(offline_settings)) as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["data"] == {"status": "ok", "version": __version__, "environment": "test"}
    assert body["meta"]["request_id"] == response.headers["x-request-id"]


async def test_unversioned_health_paths_are_gone(offline_settings: Settings) -> None:
    async with api_client(create_app(offline_settings)) as client:
        live = await client.get("/health/live")
        ready = await client.get("/health/ready")

    assert live.status_code == 404
    assert ready.status_code == 404
