"""Build ready-to-use provider instances from the environment (ADR-0019)."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx2

from worldnexus.core.settings import Settings
from worldnexus.modules.sources.providers.base import BaseProvider, ProviderContext
from worldnexus.modules.sources.providers.config import (
    ProviderConfig,
    load_provider_settings,
    resolve_provider_config,
)
from worldnexus.modules.sources.providers.health import HealthStore
from worldnexus.modules.sources.providers.http import ProviderHttpClient, Sleep
from worldnexus.modules.sources.providers.ratelimit import RateLimiter


def load_provider_config(provider: type[BaseProvider[Any]], settings: Settings) -> ProviderConfig:
    """Read the provider's ``PROVIDER_<SLUG>_*`` variables.

    Raises ``ValidationError`` when a variable is set to an invalid value.
    """
    provider_settings = load_provider_settings(provider.settings_model, provider.metadata)
    return resolve_provider_config(provider.metadata, provider_settings, settings)


def build_provider[P: BaseProvider[Any]](
    provider: type[P],
    *,
    settings: Settings,
    limiter: RateLimiter,
    health: HealthStore,
    transport: httpx2.AsyncBaseTransport | None = None,
    sleep: Sleep | None = None,
    now: Callable[[], datetime] | None = None,
) -> P:
    """Instantiate ``provider`` with its configuration and HTTP client.

    Use the result as an async context manager so its HTTP client is closed.
    ``transport``, ``sleep`` and ``now`` exist for tests.
    """
    config = load_provider_config(provider, settings)
    clock = now or (lambda: datetime.now(UTC))
    http = ProviderHttpClient(
        provider.metadata,
        config,
        limiter=limiter,
        transport=transport,
        sleep=sleep or asyncio.sleep,
        now=clock,
    )
    return provider(ProviderContext(config=config, http=http, health=health, now=clock))
