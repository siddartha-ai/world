"""Provider status routes (ADR-0019). HTTP concerns only."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response

from worldnexus.api.dependencies import RedisDep, SettingsDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.modules.sources import service
from worldnexus.modules.sources.providers.health import HealthStore, RedisHealthStore
from worldnexus.modules.sources.providers.metadata import SLUG_PATTERN
from worldnexus.modules.sources.providers.registry import ProviderRegistry, get_provider_registry
from worldnexus.modules.sources.schemas import ProviderStatus

router = APIRouter(prefix="/providers", tags=["providers"])


def get_health_store(redis: RedisDep) -> HealthStore:
    return RedisHealthStore(redis)


RegistryDep = Annotated[ProviderRegistry, Depends(get_provider_registry)]
HealthStoreDep = Annotated[HealthStore, Depends(get_health_store)]


@router.get("", summary="List providers")
async def list_providers(
    registry: RegistryDep, health: HealthStoreDep, settings: SettingsDep, response: Response
) -> ApiResponse[list[ProviderStatus]]:
    """Every registered external data provider: metadata, attribution, terms and
    documentation links, access model and request budget, whether it is
    enabled and configured, and its health as observed from real fetches.
    Credentials are never returned. This endpoint never calls a provider."""
    response.headers["Cache-Control"] = "no-store"
    return envelope(await service.list_provider_statuses(registry, health, settings))


@router.get("/{slug}", summary="Get one provider")
async def get_provider(
    slug: Annotated[str, Path(pattern=SLUG_PATTERN)],
    registry: RegistryDep,
    health: HealthStoreDep,
    settings: SettingsDep,
    response: Response,
) -> ApiResponse[ProviderStatus]:
    """One provider's metadata, configuration state and health."""
    response.headers["Cache-Control"] = "no-store"
    return envelope(await service.get_provider_status(slug, registry, health, settings))
