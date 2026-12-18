"""Centralized exception handling renders RFC 9457 Problem Details."""

from typing import ClassVar

import pytest
from fastapi import FastAPI, Query

from tests.conftest import api_client
from worldnexus.core.errors import AppError
from worldnexus.core.settings import Settings
from worldnexus.main import create_app

pytestmark = pytest.mark.anyio


class _TeapotError(AppError):
    status_code: ClassVar[int] = 418
    title: ClassVar[str] = "Teapot"
    code: ClassVar[str] = "teapot"


def _app_with_test_routes(settings: Settings) -> FastAPI:
    """The real app plus routes that exist only in this test."""
    app = create_app(settings)

    @app.get("/test/app-error")
    async def raise_app_error() -> None:
        raise _TeapotError("Short and stout.")

    @app.get("/test/crash")
    async def crash() -> None:
        raise RuntimeError("internal detail that must not leak")

    @app.get("/test/validated")
    async def validated(limit: int = Query(ge=1, le=10)) -> dict[str, int]:
        return {"limit": limit}

    return app


async def test_unknown_route_is_a_404_problem(offline_settings: Settings) -> None:
    async with api_client(create_app(offline_settings)) as client:
        response = await client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json() == {
        "type": "about:blank",
        "title": "Not Found",
        "status": 404,
        "instance": "/api/v1/does-not-exist",
        "code": "not_found",
        "request_id": response.headers["x-request-id"],
    }


async def test_wrong_method_is_a_405_problem(offline_settings: Settings) -> None:
    async with api_client(create_app(offline_settings)) as client:
        response = await client.post("/api/v1/health")

    assert response.status_code == 405
    assert response.json()["code"] == "method_not_allowed"
    assert "allow" in response.headers


async def test_validation_error_is_a_422_problem(offline_settings: Settings) -> None:
    async with api_client(_app_with_test_routes(offline_settings)) as client:
        response = await client.get("/test/validated", params={"limit": "99"})

    assert response.status_code == 422
    assert response.headers["content-type"] == "application/problem+json"
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["errors"][0]["location"] == ["query", "limit"]
    assert body["errors"][0]["type"] == "less_than_equal"


async def test_app_error_uses_its_status_title_and_code(offline_settings: Settings) -> None:
    async with api_client(_app_with_test_routes(offline_settings)) as client:
        response = await client.get("/test/app-error")

    assert response.status_code == 418
    body = response.json()
    assert body["title"] == "Teapot"
    assert body["code"] == "teapot"
    assert body["detail"] == "Short and stout."
    assert body["request_id"] == response.headers["x-request-id"]


async def test_unhandled_exception_is_a_500_problem_without_internals(
    offline_settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    async with api_client(_app_with_test_routes(offline_settings)) as client:
        response = await client.get("/test/crash", headers={"X-Request-ID": "crash-1"})

    assert response.status_code == 500
    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["x-request-id"] == "crash-1"
    body = response.json()
    assert body["code"] == "internal_server_error"
    assert body["request_id"] == "crash-1"
    assert "internal detail" not in response.text
    # ...but it is logged for operators, with the traceback.
    logged = [r for r in caplog.records if r.name == "worldnexus.errors"]
    assert len(logged) == 1
    assert logged[0].exc_info is not None
