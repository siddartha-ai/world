"""Settings validation and the .env.example contract (ADR-0011)."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from worldnexus.core.settings import Environment, LogLevel, Settings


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


_DATABASE_URL = "postgresql+psycopg://user:placeholder@localhost:5432/db"
_REDIS_URL = "redis://localhost:6379/0"


def test_cors_origins_default_to_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CORS_ALLOW_ORIGINS", raising=False)
    assert Settings(database_url=_DATABASE_URL, redis_url=_REDIS_URL).cors_allow_origins == []


def test_cors_origins_parse_from_comma_separated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", _DATABASE_URL)
    monkeypatch.setenv("REDIS_URL", _REDIS_URL)
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "http://localhost:5173, https://app.example.org/")
    monkeypatch.setenv("LOG_LEVEL", "debug")

    settings = Settings()

    assert settings.cors_allow_origins == ["http://localhost:5173", "https://app.example.org"]
    assert settings.log_level is LogLevel.DEBUG


@pytest.mark.parametrize("origin", ["*", "localhost:5173", "http://host/path", "ftp://host"])
def test_cors_origins_reject_wildcards_and_non_origins(origin: str) -> None:
    with pytest.raises(ValidationError):
        Settings(database_url=_DATABASE_URL, redis_url=_REDIS_URL, cors_allow_origins=[origin])
