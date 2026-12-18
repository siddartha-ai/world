"""Settings validation and the .env.example contract (ADR-0011)."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from worldnexus.core.settings import Environment, Settings


def _env_example_keys(path: Path) -> set[str]:
    keys: set[str] = set()
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            keys.add(line.split("=", 1)[0].strip())
    return keys


def test_every_setting_is_documented_in_env_example(env_example_path: Path) -> None:
    fields = {name.upper() for name in Settings.model_fields}
    missing = fields - _env_example_keys(env_example_path)
    assert not missing, f"Add these to .env.example: {sorted(missing)}"


def test_settings_parse_valid_values() -> None:
    settings = Settings(
        database_url="postgresql+psycopg://user:placeholder@localhost:5432/db",
        redis_url="redis://localhost:6379/0",
        environment=Environment.TEST,
    )
    assert settings.environment is Environment.TEST


def test_settings_reject_invalid_database_url() -> None:
    with pytest.raises(ValidationError):
        Settings(
            database_url="not-a-url",
            redis_url="redis://localhost:6379/0",
        )
