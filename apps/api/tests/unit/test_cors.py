"""CORS is configured only through CORS_ALLOW_ORIGINS."""

import pytest

from tests.conftest import api_client
from worldnexus.core.settings import Settings
from worldnexus.main import create_app

pytestmark = pytest.mark.anyio

_ORIGIN = "http://localhost:5173"


async def test_no_cors_headers_when_no_origins_configured(offline_settings: Settings) -> None:
    async with api_client(create_app(offline_settings)) as client:
        response = await client.get("/api/v1/health", headers={"Origin": _ORIGIN})

    assert "access-control-allow-origin" not in response.headers


async def test_allowed_origin_gets_cors_headers(offline_settings: Settings) -> None:
    settings = offline_settings.model_copy(update={"cors_allow_origins": [_ORIGIN]})
    async with api_client(create_app(settings)) as client:
        simple = await client.get("/api/v1/health", headers={"Origin": _ORIGIN})
        preflight = await client.options(
            "/api/v1/health",
            headers={"Origin": _ORIGIN, "Access-Control-Request-Method": "GET"},
        )

    assert simple.headers["access-control-allow-origin"] == _ORIGIN
    assert "x-request-id" in simple.headers["access-control-expose-headers"].lower()
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == _ORIGIN
    assert "x-request-id" in preflight.headers  # middleware order: request ID is outermost


async def test_browsers_may_send_api_keys_and_read_rate_limits(offline_settings: Settings) -> None:
    settings = offline_settings.model_copy(update={"cors_allow_origins": [_ORIGIN]})
    async with api_client(create_app(settings)) as client:
        simple = await client.get("/api/v1/health", headers={"Origin": _ORIGIN})
        preflight = await client.options(
            "/api/v1/events",
            headers={
                "Origin": _ORIGIN,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "x-api-key",
            },
        )

    assert preflight.status_code == 200
    assert "x-api-key" in preflight.headers["access-control-allow-headers"].lower()
    exposed = simple.headers["access-control-expose-headers"].lower()
    assert "ratelimit-remaining" in exposed
    assert "retry-after" in exposed


async def test_other_origin_gets_no_cors_headers(offline_settings: Settings) -> None:
    settings = offline_settings.model_copy(update={"cors_allow_origins": [_ORIGIN]})
    async with api_client(create_app(settings)) as client:
        response = await client.get("/api/v1/health", headers={"Origin": "https://evil.example"})

    assert "access-control-allow-origin" not in response.headers
