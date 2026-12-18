"""GET /api/v1/providers and /api/v1/providers/{slug}, with mocked providers and health."""

from collections.abc import Iterable
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI

from tests.conftest import api_client
from tests.fixtures.mock_providers import MockKeyedProvider, MockOpenProvider
from worldnexus.core.settings import Settings
from worldnexus.main import create_app
from worldnexus.modules.sources import (
    HealthStore,
    InMemoryHealthStore,
    ProviderRegistry,
    get_provider_registry,
)
from worldnexus.modules.sources.providers.health import (
    HealthRecord,
    HealthStoreUnavailableError,
)
from worldnexus.modules.sources.router import get_health_store

pytestmark = pytest.mark.anyio

FAKE_API_KEY = "placeholder-secret-for-status-test"


def _app(settings: Settings, health: HealthStore) -> FastAPI:
    registry = ProviderRegistry()
    registry.register(MockOpenProvider)
    registry.register(MockKeyedProvider)
    app = create_app(settings)
    app.dependency_overrides[get_provider_registry] = lambda: registry
    app.dependency_overrides[get_health_store] = lambda: health
    return app


async def test_lists_metadata_configuration_and_health(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_FIXTURE_OPEN_ENABLED", "true")
    monkeypatch.setenv("PROVIDER_FIXTURE_KEYED_ENABLED", "true")
    monkeypatch.setenv("PROVIDER_FIXTURE_KEYED_API_KEY", FAKE_API_KEY)
    health = InMemoryHealthStore()
    await health.record_failure("fixture-open", datetime.now(UTC), "timeout", "no response in 10s")

    async with api_client(_app(offline_settings, health)) as client:
        response = await client.get("/api/v1/providers")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert FAKE_API_KEY not in response.text
    data = response.json()["data"]
    assert [p["slug"] for p in data] == ["fixture-keyed", "fixture-open"]
    keyed, open_ = data
    assert keyed["terms_url"] == "https://example.org/terms"
    assert keyed["documentation_url"] == "https://example.org/docs"
    assert keyed["attribution"] == {
        "text": "FIXTURE data courtesy of Example",
        "url": "https://example.org/",
        "license": "FIXTURE-LICENSE",
        "license_url": None,
    }
    assert keyed["access"]["model"] == "freemium"
    assert keyed["access"]["rate_limits"] == [
        {"requests": 2, "period_seconds": 60},
        {"requests": 5, "period_seconds": 86400},
    ]
    assert keyed["auth"] == {
        "kind": "api_key_header",
        "required": True,
        "credentials_configured": True,
    }
    assert keyed["health"]["status"] == "unknown"
    assert open_["health"]["status"] == "degraded"
    assert open_["health"]["last_error_code"] == "timeout"
    assert open_["health"]["consecutive_failures"] == 1


async def test_disabled_and_unconfigured_states(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_FIXTURE_KEYED_ENABLED", "true")
    async with api_client(_app(offline_settings, InMemoryHealthStore())) as client:
        data = {p["slug"]: p for p in (await client.get("/api/v1/providers")).json()["data"]}

    assert data["fixture-open"]["enabled"] is False
    assert data["fixture-open"]["health"]["status"] == "disabled"
    assert data["fixture-keyed"]["auth"]["credentials_configured"] is False
    assert data["fixture-keyed"]["health"]["status"] == "not_configured"


async def test_invalid_variables_are_named_but_not_echoed(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_FIXTURE_OPEN_RATE_LIMITS", "weird-value-123")
    async with api_client(_app(offline_settings, InMemoryHealthStore())) as client:
        response = await client.get("/api/v1/providers/fixture-open")

    body = response.json()["data"]
    assert body["config_errors"] == ["PROVIDER_FIXTURE_OPEN_RATE_LIMITS"]
    assert body["health"]["status"] == "not_configured"
    assert "weird-value-123" not in response.text


async def test_single_provider_and_not_found(offline_settings: Settings) -> None:
    async with api_client(_app(offline_settings, InMemoryHealthStore())) as client:
        found = await client.get("/api/v1/providers/fixture-open")
        missing = await client.get("/api/v1/providers/fixture-missing")
        malformed = await client.get("/api/v1/providers/Not%20A%20Slug")

    assert found.status_code == 200
    assert found.json()["data"]["name"] == "FIXTURE fixture-open"
    assert missing.status_code == 404
    assert missing.json()["code"] == "provider_not_found"
    assert malformed.status_code == 422


async def test_health_store_outage_is_a_503(offline_settings: Settings) -> None:
    class DownStore(InMemoryHealthStore):
        async def get_many(self, providers: Iterable[str]) -> dict[str, HealthRecord]:
            raise HealthStoreUnavailableError("ConnectionError")

    async with api_client(_app(offline_settings, DownStore())) as client:
        response = await client.get("/api/v1/providers")

    assert response.status_code == 503
    assert response.json()["code"] == "provider_health_unavailable"


async def test_empty_registry_lists_nothing(offline_settings: Settings) -> None:
    app = create_app(offline_settings)
    app.dependency_overrides[get_provider_registry] = ProviderRegistry
    app.dependency_overrides[get_health_store] = InMemoryHealthStore
    async with api_client(app) as client:
        response = await client.get("/api/v1/providers")
    assert response.json()["data"] == []
