"""Typed application settings, read from environment variables (ADR-0011).

Every field here must also appear in the repository's ``.env.example``;
``tests/unit/test_settings.py`` enforces that.
"""

from enum import StrEnum
from functools import lru_cache

from pydantic import Field, PostgresDsn, RedisDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """Application configuration. Fails fast on missing or invalid values."""

    # Values come from process environment variables only. docker compose
    # injects them for the containers; see .env.example for the full list.
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: PostgresDsn = Field(
        description="SQLAlchemy URL, e.g. postgresql+psycopg://user:pass@host:5432/db",
    )
    redis_url: RedisDsn = Field(description="Redis URL, e.g. redis://host:6379/0")
    environment: Environment = Environment.DEVELOPMENT


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, loaded once."""
    return Settings()  # required values come from the environment
