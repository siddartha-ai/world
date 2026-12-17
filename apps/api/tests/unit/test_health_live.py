"""Liveness must not depend on any backing service."""

from fastapi.testclient import TestClient

from worldnexus.core.settings import Settings
from worldnexus.main import create_app


def test_live_returns_ok_without_backing_services() -> None:
    # Ports 1 are closed on purpose: liveness must not touch Postgres or Redis.
    settings = Settings(
        database_url="postgresql+psycopg://user:placeholder@127.0.0.1:1/db",
        redis_url="redis://127.0.0.1:1/0",
    )
    with TestClient(create_app(settings)) as client:
        response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
