"""The OpenAPI document is generated and served under /api/v1."""

import json
from pathlib import Path

import pytest

from tests.conftest import api_client
from worldnexus.core.settings import Settings
from worldnexus.main import create_app

pytestmark = pytest.mark.anyio


async def test_openapi_document_describes_v1_endpoints(offline_settings: Settings) -> None:
    async with api_client(create_app(offline_settings)) as client:
        response = await client.get("/api/v1/openapi.json")

    assert response.status_code == 200
    document = response.json()
    assert document["info"]["title"] == "WorldNexus API"
    assert set(document["paths"]) == {
        "/api/v1/health",
        "/api/v1/health/ready",
        "/api/v1/providers",
        "/api/v1/plugins",
        "/api/v1/plugins/layers",
        "/api/v1/providers/{slug}",
        "/api/v1/admin/pipeline",
        "/api/v1/admin/pipeline/jobs",
        "/api/v1/admin/pipeline/jobs/{job_id}",
        "/api/v1/admin/pipeline/jobs/{job_id}/retry",
        "/api/v1/admin/pipeline/jobs/retry-dead",
        "/api/v1/analysis/ask",
        "/api/v1/analysis/briefing",
        "/api/v1/risk/overview",
        "/api/v1/risk/countries/{code}",
        "/api/v1/analysis/events/{event_id}/evidence",
        "/api/v1/analysis/events/{event_id}/correlations",
        "/api/v1/countries",
        "/api/v1/events",
        "/api/v1/events/points",
        "/api/v1/events/stats",
        "/api/v1/events/sources",
        "/api/v1/events/{event_id}/related",
        "/api/v1/events/categories",
        "/api/v1/events/{event_id}",
        "/api/v1/events/{event_id}/sources",
        "/api/v1/countries/{code}",
        "/api/v1/earthquakes",
        "/api/v1/weather",
        "/api/v1/news",
        "/api/v1/headlines",
        "/api/v1/headlines/stats",
        "/api/v1/stream/events",
        "/api/v1/admin/usage",
        "/api/v1/admin/workers",
        "/api/v1/countries/activity",
        "/api/v1/analysis/impact-graph/seeds",
        "/api/v1/analysis/impact-graph/node",
        "/api/v1/countries/{code}/profile",
        "/api/v1/scenarios",
        "/api/v1/events/timeline",
        "/api/v1/events/export",
        "/api/v1/scenarios/models",
        "/api/v1/scenarios/run",
        "/api/v1/scenarios/{scenario_id}",
        "/api/v1/live/aurora",
        "/api/v1/live/station",
        "/api/v1/live/weather",
    }
    ready = document["paths"]["/api/v1/health/ready"]["get"]["responses"]
    assert {"200", "503", "default"} <= set(ready)
    assert "ProblemDetails" in document["components"]["schemas"]


async def test_interactive_docs_are_served(offline_settings: Settings) -> None:
    async with api_client(create_app(offline_settings)) as client:
        swagger = await client.get("/api/v1/docs")
        redoc = await client.get("/api/v1/redoc")

    assert swagger.status_code == 200
    assert redoc.status_code == 200


def test_web_client_snapshot_matches_the_api(offline_settings: Settings) -> None:
    """The web app's committed OpenAPI snapshot is current (ADR-0023).

    Fails after an API change until ``make api-client`` is run. Skipped where
    the web app is not mounted (inside the api container).
    """
    snapshot = next(
        (
            parent / "apps/web/src/lib/api/openapi.json"
            for parent in Path(__file__).resolve().parents
            if (parent / "apps/web/src/lib/api/openapi.json").is_file()
        ),
        None,
    )
    if snapshot is None:
        pytest.skip("apps/web is not available here")
    expected = json.loads(json.dumps(create_app(offline_settings).openapi()))
    assert json.loads(snapshot.read_text()) == expected, "run `make api-client`"


def test_sdk_snapshot_matches_the_api(offline_settings: Settings) -> None:
    """The SDKs' committed OpenAPI snapshot is current (ADR-0036).

    The TypeScript SDK's types are generated from it and the Python SDK's models
    are checked against it. Fails after an API change until ``make api-client``
    is run. Skipped where the SDKs are not mounted (inside the api container).
    """
    snapshot = next(
        (
            parent / "sdks/openapi.json"
            for parent in Path(__file__).resolve().parents
            if (parent / "sdks/openapi.json").is_file()
        ),
        None,
    )
    if snapshot is None:
        pytest.skip("sdks/ is not available here")
    expected = json.loads(json.dumps(create_app(offline_settings).openapi()))
    assert json.loads(snapshot.read_text()) == expected, "run `make api-client`"
