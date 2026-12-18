"""Provider configuration from environment variables (ADR-0011, ADR-0019).

Framework-wide defaults are fields of :class:`~worldnexus.core.settings.Settings`
(``PROVIDERS_DEFAULT_*``). Each provider then reads its own variables under
``PROVIDER_<SLUG>_`` (slug upper-cased, ``-`` becomes ``_``):

=================================  ==========================================
``PROVIDER_<SLUG>_ENABLED``        ``true`` to allow fetching. Default ``false``.
``PROVIDER_<SLUG>_API_KEY``        Credential, for providers that use one.
``PROVIDER_<SLUG>_TIMEOUT_SECONDS``  Overrides the default request timeout.
``PROVIDER_<SLUG>_MAX_RETRIES``    Overrides the default retry count.
``PROVIDER_<SLUG>_RATE_LIMITS``    Overrides the documented budget, e.g.
                                   ``60/60,10000/86400`` (requests/seconds).
``PROVIDER_<SLUG>_POLL_INTERVAL_SECONDS``  Overrides how often scheduled
                                   ingestion polls the provider.
=================================  ==========================================

A provider that needs more settings subclasses :class:`ProviderSettings` and
names the subclass in its ``settings_model``.
"""

from dataclasses import dataclass
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from worldnexus.core.settings import Settings
from worldnexus.modules.sources.providers.metadata import ProviderMetadata, RateWindow


def parse_rate_limits(value: str) -> tuple[RateWindow, ...]:
    """Parse ``"60/60,10000/86400"`` into rate windows."""
    windows: list[RateWindow] = []
    for part in value.split(","):
        item = part.strip()
        if not item:
            continue
        requests, sep, period = item.partition("/")
        if not sep:
            msg = f"rate limit must look like <requests>/<seconds>, got {item!r}"
            raise ValueError(msg)
        windows.append(RateWindow(requests=int(requests), period_seconds=int(period)))
    if not windows:
        raise ValueError("rate limits must list at least one <requests>/<seconds> window")
    return tuple(windows)


class ProviderSettings(BaseSettings):
    """One provider's environment variables. Read with :func:`load_provider_settings`."""

    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    enabled: bool = False
    api_key: SecretStr | None = None
    timeout_seconds: float | None = Field(default=None, gt=0, le=300)
    max_retries: int | None = Field(default=None, ge=0, le=10)
    rate_limits: Annotated[tuple[RateWindow, ...] | None, NoDecode] = None
    poll_interval_seconds: int | None = Field(default=None, ge=60, le=7 * 86_400)

    @field_validator("api_key", mode="before")
    @classmethod
    def _blank_key_is_none(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("rate_limits", mode="before")
    @classmethod
    def _parse_rate_limits(cls, value: object) -> object:
        if isinstance(value, str):
            return parse_rate_limits(value) if value.strip() else None
        return value


def load_provider_settings[S: ProviderSettings](model: type[S], metadata: ProviderMetadata) -> S:
    """Read ``model`` from the process environment under ``PROVIDER_<SLUG>_``."""
    return model(_env_prefix=metadata.env_prefix)  # values come from the environment


@dataclass(frozen=True, slots=True)
class ProviderConfig:
    """Resolved configuration: provider settings merged with the framework defaults."""

    enabled: bool
    api_key: SecretStr | None
    timeout_seconds: float
    max_retries: int
    rate_limits: tuple[RateWindow, ...]
    backoff_base_seconds: float
    backoff_max_seconds: float
    max_response_bytes: int
    rate_limit_max_wait_seconds: float
    # None: the provider is not polled on a schedule (manual ingestion only).
    poll_interval_seconds: int | None
    settings: ProviderSettings

    @property
    def has_credentials(self) -> bool:
        return self.api_key is not None


def resolve_provider_config(
    metadata: ProviderMetadata, provider_settings: ProviderSettings, defaults: Settings
) -> ProviderConfig:
    return ProviderConfig(
        enabled=provider_settings.enabled,
        api_key=provider_settings.api_key,
        timeout_seconds=provider_settings.timeout_seconds
        or defaults.providers_default_timeout_seconds,
        max_retries=(
            provider_settings.max_retries
            if provider_settings.max_retries is not None
            else defaults.providers_default_max_retries
        ),
        rate_limits=provider_settings.rate_limits or metadata.access.rate_limits,
        backoff_base_seconds=defaults.providers_backoff_base_seconds,
        backoff_max_seconds=defaults.providers_backoff_max_seconds,
        max_response_bytes=defaults.providers_max_response_bytes,
        rate_limit_max_wait_seconds=defaults.providers_rate_limit_max_wait_seconds,
        poll_interval_seconds=provider_settings.poll_interval_seconds
        or metadata.poll_interval_seconds,
        settings=provider_settings,
    )
