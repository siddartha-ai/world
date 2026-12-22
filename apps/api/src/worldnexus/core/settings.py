"""Typed application settings, read from environment variables (ADR-0011).

Every field here must also appear in the repository's ``.env.example``;
``tests/unit/test_settings.py`` enforces that.
"""

from enum import StrEnum
from functools import lru_cache
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import (
    Field,
    HttpUrl,
    PostgresDsn,
    RedisDsn,
    SecretStr,
    field_validator,
    model_validator,
)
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


class LLMProviderKind(StrEnum):
    """Which language model service the analysis module may call (ADR-0014, ADR-0024)."""

    NONE = "none"  # no model: deterministic rules only
    ANTHROPIC = "anthropic"  # the Anthropic Messages API
    OPENAI_COMPATIBLE = "openai-compatible"  # any /v1/chat/completions server (incl. local)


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

    # Plugins (ADR-0038). Installed plugins stay off until their id is listed here.
    plugins_enabled: Annotated[list[str], NoDecode] = Field(
        default_factory=list,
        description="Comma-separated ids of installed plugins to load. Empty: none.",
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

    # Intelligence processing pipeline (ADR-0024).
    analysis_pipeline_enabled: bool = Field(
        default=True, description="Schedule the processing pipeline on the analysis queue."
    )
    analysis_pipeline_interval_seconds: int = Field(default=60, ge=10, le=86_400)
    analysis_pipeline_batch_size: int = Field(default=100, ge=1, le=5_000)
    analysis_pipeline_max_attempts: int = Field(default=5, ge=1, le=50)

    # Optional language model (ADR-0014, ADR-0024). "none" keeps every stage deterministic.
    analysis_llm_provider: LLMProviderKind = LLMProviderKind.NONE
    analysis_llm_model: str = Field(default="", max_length=200)
    analysis_llm_api_key: SecretStr | None = Field(
        default=None, description="Credential for the model provider. Never logged."
    )
    analysis_llm_base_url: HttpUrl | None = Field(
        default=None, description="Provider endpoint; required for openai-compatible."
    )
    analysis_llm_timeout_seconds: float = Field(default=60.0, gt=0, le=600)
    analysis_llm_max_output_tokens: int = Field(default=2_000, ge=64, le=32_000)
    analysis_llm_summaries: bool = Field(
        default=False, description="Let the summary stage ask the model (costs tokens per event)."
    )
    analysis_llm_extraction: bool = Field(
        default=False,
        description="Let the interpretation stage ask the model (costs tokens per record).",
    )
    analysis_llm_analyst: bool = Field(
        default=False,
        description="Let the AI analyst ask the model (costs tokens per question).",
    )
    analysis_llm_translate: bool = Field(
        default=False,
        description="Let the translation stage ask the model for English translations of"
        " non-English text (costs tokens per record; ADR-0039).",
    )
    # Questions per client IP per minute for POST /api/v1/analysis/ask; 0 turns the limit off.
    analyst_rate_limit_per_minute: int = Field(default=20, ge=0, le=10_000)
    # Saved scenarios per client IP per minute for POST /api/v1/scenarios; 0 turns it off.
    scenario_rate_limit_per_minute: int = Field(default=20, ge=0, le=10_000)

    # Public API limits (ADR-0034): requests per minute for every /api/v1 route except
    # health, per client IP without an API key and per key with one; 0 turns a limit off.
    public_api_rate_limit_per_minute: int = Field(default=120, ge=0, le=100_000)
    api_key_rate_limit_per_minute: int = Field(default=600, ge=0, le=100_000)
    # Server-sent event stream of new events (GET /api/v1/stream/events).
    stream_poll_seconds: float = Field(default=5.0, ge=0.05, le=300)
    stream_max_seconds: float = Field(default=900.0, ge=0.1, le=86_400)
    stream_max_connections: int = Field(default=50, ge=0, le=10_000)

    # Largest request body the API reads (JSON bodies are read into memory whole).
    max_request_body_bytes: int = Field(default=1_048_576, ge=1024, le=100 * 1_048_576)

    # Operator API (/api/v1/admin). Empty: the admin API answers 404.
    admin_api_token: SecretStr | None = Field(default=None, min_length=32)

    # Database connection pool of each API process (ADR-0037). Workers open short-lived
    # connections per task instead.
    db_pool_size: int = Field(default=5, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=200)
    db_pool_timeout_seconds: float = Field(default=10.0, gt=0, le=120)
    db_pool_recycle_seconds: int = Field(default=1800, ge=30, le=86_400)

    # Prometheus metrics at GET /metrics (ADR-0037), for the operator's monitoring only.
    metrics_enabled: bool = True
    metrics_token: SecretStr | None = Field(
        default=None, min_length=32, description="If set, /metrics needs 'Bearer <token>'."
    )

    @model_validator(mode="after")
    def _production_rules(self) -> "Settings":
        """Refuse settings that are only acceptable on a developer machine."""
        if self.environment is not Environment.PRODUCTION:
            return self
        problems: list[str] = []
        if self.log_level is LogLevel.DEBUG:
            problems.append("LOG_LEVEL=DEBUG")
        if not self.redis_url.password:
            problems.append("REDIS_URL without a password")
        db_user = self.database_url.hosts()[0].get("username") or ""
        if db_user in {"postgres", ""}:
            problems.append("DATABASE_URL must name a dedicated, non-superuser role")
        local = ("http://localhost", "http://127.0.0.1")
        if any(origin.startswith(local) for origin in self.cors_allow_origins):
            problems.append("CORS_ALLOW_ORIGINS lists a localhost origin")
        if self.metrics_enabled and self.metrics_token is None:
            # The API may be reachable from the internet (managed hosting): never serve
            # operational metrics without a credential there.
            problems.append("METRICS_ENABLED without METRICS_TOKEN")
        if problems:
            msg = "not allowed when ENVIRONMENT=production: " + "; ".join(problems)
            raise ValueError(msg)
        return self

    @field_validator("analysis_llm_api_key", "admin_api_token", "metrics_token", mode="before")
    @classmethod
    def _empty_secret_is_none(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("analysis_llm_base_url", mode="before")
    @classmethod
    def _empty_url_is_none(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_log_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("plugins_enabled", mode="before")
    @classmethod
    def _split_plugins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip().lower() for item in value.split(",") if item.strip()]
        return value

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
