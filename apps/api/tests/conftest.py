"""Shared fixtures."""

from pathlib import Path

import pytest

# Inside docker compose the repository root is not mounted; the api service
# mounts the root .env.example read-only at this path instead.
_CONTAINER_ENV_EXAMPLE = Path("/workspace/.env.example")


@pytest.fixture
def env_example_path() -> Path:
    """Locate the repository's .env.example from the host checkout or the container."""
    candidates = [p / ".env.example" for p in Path(__file__).resolve().parents]
    candidates.append(_CONTAINER_ENV_EXAMPLE)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    pytest.fail(".env.example not found (expected at the repository root)")
