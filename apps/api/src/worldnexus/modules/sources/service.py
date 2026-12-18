"""Sources module services: stored source record lookups and external provider status."""

import uuid
from collections.abc import Iterable
from datetime import UTC, datetime

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.core.errors import AppError
from worldnexus.core.settings import Settings
from worldnexus.modules.sources.providers.config import ProviderConfig
from worldnexus.modules.sources.providers.factory import load_provider_config
from worldnexus.modules.sources.providers.health import (
    HealthRecord,
    HealthStatus,
    HealthStore,
    HealthStoreUnavailableError,
    derive_status,
)
from worldnexus.modules.sources.providers.registry import (
    ProviderClass,
    ProviderRegistry,
    UnknownProviderError,
)
from worldnexus.modules.sources.repository import RecordLookupRepository
from worldnexus.modules.sources.schemas import (
    AccessOut,
    AttributionOut,
    AuthOut,
    HealthOut,
    ProviderStatus,
)

# A source record's natural key: (source slug, provider's external id).
RecordKey = tuple[str, str]


async def resolve_valid_record_ids(
    session: AsyncSession, keys: Iterable[RecordKey]
) -> dict[RecordKey, uuid.UUID]:
    """Map record keys to ids. Unknown and quarantined records are left out of the result."""
    return await RecordLookupRepository(session).valid_ids_by_key(sorted(set(keys)))


async def record_keys_for_ids(
    session: AsyncSession, ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, RecordKey]:
    return await RecordLookupRepository(session).keys_by_id(sorted(set(ids)))


# -- External data providers (ADR-0019) -----------------------------------


class ProviderNotFoundError(AppError):
    status_code = 404
    title = "Provider not found"
    code = "provider_not_found"


class ProviderHealthUnavailableError(AppError):
    status_code = 503
    title = "Provider health unavailable"
    code = "provider_health_unavailable"


def _status_for(
    provider: ProviderClass, settings: Settings, record: HealthRecord | None, now: datetime
) -> ProviderStatus:
    metadata = provider.metadata
    config_errors: list[str] = []
    config: ProviderConfig | None
    try:
        config = load_provider_config(provider, settings)
    except ValidationError as exc:
        config = None
        config_errors = sorted(
            {
                metadata.env_prefix + "_".join(str(part) for part in error["loc"]).upper()
                for error in exc.errors(include_input=False)
            }
        )
    enabled = config.enabled if config else False
    has_credentials = config.has_credentials if config else False
    status = (
        HealthStatus.NOT_CONFIGURED
        if config_errors
        else derive_status(
            enabled=enabled,
            credentials_missing=metadata.auth.credentials_required and not has_credentials,
            record=record,
            now=now,
        )
    )
    health = record or HealthRecord()
    return ProviderStatus(
        slug=metadata.slug,
        name=metadata.name,
        description=metadata.description,
        domain=metadata.domain,
        publisher=metadata.publisher,
        homepage_url=metadata.homepage_url,
        documentation_url=metadata.documentation_url,
        terms_url=metadata.terms_url,
        review_doc=metadata.review_doc,
        attribution=AttributionOut.model_validate(metadata.attribution, from_attributes=True),
        access=AccessOut(
            model=metadata.access.model,
            rate_limits=list(config.rate_limits if config else metadata.access.rate_limits),
            notes=metadata.access.notes,
            pricing_url=metadata.access.pricing_url,
        ),
        auth=AuthOut(
            kind=metadata.auth.kind,
            required=metadata.auth.credentials_required,
            credentials_configured=has_credentials,
        ),
        enabled=enabled,
        config_errors=config_errors,
        health=HealthOut(status=status, **health.model_dump()),
    )


async def list_provider_statuses(
    registry: ProviderRegistry,
    health: HealthStore,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> list[ProviderStatus]:
    """Every registered provider with its configuration state and observed health.

    Reads the environment and the health store only; never calls a provider.
    """
    providers = list(registry)
    try:
        records = await health.get_many(p.metadata.slug for p in providers)
    except HealthStoreUnavailableError as exc:
        raise ProviderHealthUnavailableError("Provider health cannot be read right now.") from exc
    moment = now or datetime.now(UTC)
    return [
        _status_for(provider, settings, records.get(provider.metadata.slug), moment)
        for provider in providers
    ]


async def get_provider_status(
    slug: str,
    registry: ProviderRegistry,
    health: HealthStore,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> ProviderStatus:
    try:
        provider = registry.get(slug)
    except UnknownProviderError as exc:
        raise ProviderNotFoundError(f"No provider is registered as {slug!r}.") from exc
    try:
        records = await health.get_many([slug])
    except HealthStoreUnavailableError as exc:
        raise ProviderHealthUnavailableError("Provider health cannot be read right now.") from exc
    return _status_for(provider, settings, records.get(slug), now or datetime.now(UTC))
