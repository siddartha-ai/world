"""Typed application settings, read from environment variables (ADR-0011).

Every field here must also appear in the repository's ``.env.example``;
``tests/unit/test_settings.py`` enforces that.
"""

from enum import StrEnum
from functools import lru_cache
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import Field, PostgresDsn, RedisDsn, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class LogLevel(StrEnum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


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
    log_level: LogLevel = LogLevel.INFO
    # NoDecode: read the raw string and split it ourselves, so the variable is
    # a plain comma-separated list instead of JSON.
    cors_allow_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=list,
        description="Comma-separated browser origins allowed to call the API. Empty: no CORS.",
    )

    # External data providers (ADR-0019). Defaults for every provider; each
    # provider reads its own PROVIDER_<SLUG>_* variables on top of these.
    providers_default_timeout_seconds: float = Field(default=10.0, gt=0, le=300)
    providers_default_max_retries: int = Field(default=3, ge=0, le=10)
    providers_backoff_base_seconds: float = Field(default=1.0, gt=0, le=60)
    providers_backoff_max_seconds: float = Field(default=60.0, gt=0, le=3600)
    providers_max_response_bytes: int = Field(default=10 * 1024 * 1024, gt=0, le=512 * 1024 * 1024)
    providers_rate_limit_max_wait_seconds: float = Field(
        default=30.0,
        ge=0,
        le=3600,
        description="Longest wait for request budget or Retry-After before giving up the fetch.",
    )

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_log_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("cors_allow_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
        return value

    @field_validator("cors_allow_origins")
    @classmethod
    def _validate_origins(cls, origins: list[str]) -> list[str]:
        origins = [origin.rstrip("/") for origin in origins]
        for origin in origins:
            parts = urlsplit(origin)
            if (
                parts.scheme not in {"http", "https"}
                or not parts.netloc
                or parts.path
                or parts.query
                or parts.fragment
            ):
                # Wildcards are rejected on purpose: list each origin explicitly.
                msg = f"CORS origin must look like scheme://host[:port], got {origin!r}"
                raise ValueError(msg)
        return origins


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, loaded once."""
    return Settings()  # required values come from the environment
