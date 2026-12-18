"""Integration tests run against the real PostGIS and Redis from docker compose."""

import pytest
from pydantic import ValidationError

from worldnexus.core.settings import Settings


@pytest.fixture
def settings() -> Settings:
    try:
        return Settings()  # values come from the environment
    except ValidationError as exc:  # pragma: no cover - configuration problem, not a test result
        pytest.fail(f"Integration tests need DATABASE_URL and REDIS_URL: {exc}")
