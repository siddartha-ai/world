"""Shared fixtures and helpers."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx2
import pytest
from fastapi import FastAPI

from worldnexus.core.settings import Settings

# Inside docker compose the repository root is not mounted; the api service
# mounts the root .env.example read-only at this path instead.
_CONTAINER_ENV_EXAMPLE = Path("/workspace/.env.example")


@pytest.fixture(autouse=True)
def _no_public_rate_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests make many requests a minute from one client: switch the public API rate
    limits off unless a test sets them (tests/integration/test_public_api_access.py)."""
    monkeypatch.setenv("PUBLIC_API_RATE_LIMIT_PER_MINUTE", "0")
    monkeypatch.setenv("API_KEY_RATE_LIMIT_PER_MINUTE", "0")


@pytest.fixture
def anyio_backend() -> str:
    """Run ``@pytest.mark.anyio`` tests on asyncio (the server's event loop)."""
    return "asyncio"


@pytest.fixture
def env_example_path() -> Path:
    """Locate the repository's .env.example from the host checkout or the container."""
    candidates = [p / ".env.example" for p in Path(__file__).resolve().parents]
    candidates.append(_CONTAINER_ENV_EXAMPLE)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    pytest.fail(".env.example not found (expected at the repository root)")


@pytest.fixture
def offline_settings() -> Settings:
    """Settings whose services are unreachable on purpose (port 1 is closed).

    For tests that must prove they never touch PostgreSQL or Redis.
    """
    return Settings(
        database_url="postgresql+psycopg://user:placeholder@127.0.0.1:1/db",
        redis_url="redis://127.0.0.1:1/0",
        environment="test",
        # Explicit, so the host's or container's environment can't change results.
        cors_allow_origins=[],
        analysis_pipeline_enabled=False,
        analysis_llm_provider="none",
        admin_api_token=None,
    )


@asynccontextmanager
async def api_client(app: FastAPI) -> AsyncIterator[httpx2.AsyncClient]:
    """An HTTPX client calling ``app`` in-process, with its lifespan running."""
    async with (
        app.router.lifespan_context(app),
        httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        yield client


# --- optional live smoke tests (tests/live) ------------------------------------------


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("worldnexus")
    group.addoption(
        "--run-live",
        action="store_true",
        default=False,
        help="run tests/live, which call the real provider APIs (off by default)",
    )
    group.addoption(
        "--record-fixtures",
        action="store_true",
        default=False,
        help="with --run-live: save the real responses under tests/fixtures/<slug>/recorded/",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--run-live"):
        return
    skip = pytest.mark.skip(reason="live provider test: pass --run-live to run it")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)
