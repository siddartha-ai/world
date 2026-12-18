"""The OpenAPI document is generated and served under /api/v1."""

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
        "/api/v1/providers/{slug}",
        "/api/v1/admin/pipeline",
        "/api/v1/admin/pipeline/jobs",
        "/api/v1/admin/pipeline/jobs/{job_id}",
        "/api/v1/admin/pipeline/jobs/{job_id}/retry",
        "/api/v1/admin/pipeline/jobs/retry-dead",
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
