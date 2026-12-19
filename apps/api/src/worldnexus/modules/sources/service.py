"""Sources module services: stored source record lookups and external provider status."""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.core.errors import AppError
from worldnexus.core.settings import Settings
from worldnexus.modules.sources.models import Source, SourceRecord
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
from worldnexus.modules.sources.repository import RecordFeedRepository, RecordLookupRepository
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


@dataclass(frozen=True, slots=True)
class RecordSnapshot:
    """A stored source record as other modules see it: provenance plus the raw payload.

    A copy taken at read time. The payload is the provider's published JSON and
    must be treated as untrusted input.
    """

    id: uuid.UUID
    source_slug: str
    source_name: str
    source_license: str
    source_attribution: str
    source_type: str  # primary | official | news | aggregator | unknown (ADR-0027)
    external_id: str
    source_url: str | None
    published_at: datetime | None
    source_updated_at: datetime | None
    fetched_at: datetime
    updated_at: datetime
    content_hash: str
    status: str
    # Any: raw provider JSON, shape varies per source.
    payload: dict[str, Any] | list[Any]


def _snapshot(record: SourceRecord, source: Source) -> RecordSnapshot:
    return RecordSnapshot(
        id=record.id,
        source_slug=source.slug,
        source_name=source.name,
        source_license=source.license,
        source_attribution=source.attribution,
        source_type=source.source_type,
        external_id=record.external_id,
        source_url=record.source_url,
        published_at=record.published_at,
        source_updated_at=record.source_updated_at,
        fetched_at=record.fetched_at,
        updated_at=record.updated_at,
        content_hash=record.content_hash,
        status=record.status.value,
        payload=record.payload,
    )


@dataclass(frozen=True, slots=True)
class RecordVersion:
    """One stored version of a record, for change feeds: no payload."""

    id: uuid.UUID
    content_hash: str
    updated_at: datetime

    @property
    def feed_position(self) -> tuple[datetime, uuid.UUID]:
        return (self.updated_at, self.id)


async def record_versions_changed_since(
    session: AsyncSession, after: tuple[datetime, uuid.UUID] | None, *, limit: int = 500
) -> list[RecordVersion]:
    """Valid records stored or changed after ``after`` (an ``(updated_at, id)`` position),
    oldest change first. Callers keep the last position and pass it back; because
    concurrent transactions can commit out of order, they should re-read a short
    overlap and deduplicate (the analysis pipeline does, ADR-0024)."""
    rows = await RecordFeedRepository(session).versions_changed_since(after, limit=limit)
    return [RecordVersion(*row) for row in rows]


async def record_snapshots(
    session: AsyncSession, ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, RecordSnapshot]:
    """Stored records by id, valid or quarantined. Unknown ids are left out."""
    rows = await RecordFeedRepository(session).by_ids(sorted(set(ids)))
    return {record.id: _snapshot(record, source) for record, source in rows}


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
