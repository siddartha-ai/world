"""Live layers: polling their providers in the background and reading the latest snapshot."""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final

import httpx2
from pydantic import BaseModel, ValidationError
from redis.asyncio import Redis

from worldnexus.core.settings import Settings
from worldnexus.modules.live import store
from worldnexus.modules.live.connectors.nasa_iss import NasaIssProvider
from worldnexus.modules.live.connectors.noaa_aurora import NoaaAuroraProvider
from worldnexus.modules.live.connectors.open_meteo_current import OpenMeteoCurrentProvider
from worldnexus.modules.live.orbit import ground_point, position_at
from worldnexus.modules.live.schemas import (
    AuroraForecast,
    AuroraLayer,
    CitiesWeather,
    CityWeatherLayer,
    Ephemeris,
    LayerCredit,
    LayerStatus,
    StationLayer,
    StationTrack,
)
from worldnexus.modules.sources import (
    BaseProvider,
    FetchWindow,
    ProviderError,
    RateLimiter,
    RedisHealthStore,
    RedisRateLimitBackend,
    build_provider,
    load_provider_config,
)

logger = logging.getLogger("worldnexus.live")

RETRY_SECONDS: Final = 300
# About half an orbit behind the station and one ahead, a point a minute.
TRACK_PAST: Final = timedelta(minutes=46)
TRACK_FUTURE: Final = timedelta(minutes=93)
_TRACK_STEP: Final = timedelta(minutes=1)


@dataclass(frozen=True, slots=True)
class LiveLayer:
    provider: type[BaseProvider[Any]]
    model: type[BaseModel]
    # Older than this, a snapshot is no longer shown as the present.
    max_age: timedelta


AURORA: Final = LiveLayer(NoaaAuroraProvider, AuroraForecast, timedelta(hours=2))
STATION: Final = LiveLayer(NasaIssProvider, Ephemeris, timedelta(hours=46))
CITY_WEATHER: Final = LiveLayer(OpenMeteoCurrentProvider, CitiesWeather, timedelta(hours=3))
LIVE_LAYERS: Final = (AURORA, STATION, CITY_WEATHER)


def poll_interval(layer: LiveLayer, settings: Settings) -> int | None:
    """Seconds between polls, or None when the provider is off or its variables are invalid."""
    try:
        config = load_provider_config(layer.provider, settings)
    except ValidationError:
        return None
    return config.poll_interval_seconds if config.enabled else None


async def refresh_layer(
    layer: LiveLayer,
    *,
    settings: Settings,
    redis: Redis,
    transport: httpx2.AsyncBaseTransport | None = None,
    now: Callable[[], datetime] | None = None,
) -> str:
    """Fetch one layer now and replace its snapshot. Returns what happened; never raises
    for a provider failure, which leaves the previous snapshot in place."""
    slug = layer.provider.metadata.slug
    provider = build_provider(
        layer.provider,
        settings=settings,
        limiter=RateLimiter(RedisRateLimitBackend(redis)),
        health=RedisHealthStore(redis),
        transport=transport,
        now=now,
    )
    async with provider:
        try:
            result = await provider.collect(FetchWindow())
        except ProviderError as exc:
            return f"failed: {exc.code}: {exc.message}"
    if not result.normalized:
        issues = [issue.message for item in result.rejected for issue in item.issues]
        logger.warning(
            "live layer data rejected",
            extra={"fields": {"provider": slug, "issues": issues[:5]}},
        )
        return f"failed: {'; '.join(issues[:5])}"
    snapshot = store.Snapshot[Any](fetched_at=result.fetched_at, item=result.normalized[0].item)
    await store.save(redis, slug, snapshot, layer.max_age)
    return "refreshed"


async def refresh_due_layers(
    *, settings: Settings, redis: Redis, layers: Sequence[LiveLayer] = LIVE_LAYERS
) -> dict[str, str]:
    """Poll every enabled layer whose interval has passed. One failing never stops the others."""
    outcomes: dict[str, str] = {}
    for layer in layers:
        slug = layer.provider.metadata.slug
        interval = poll_interval(layer, settings)
        if interval is None or not await store.claim_poll(redis, slug, interval):
            continue
        outcome = "failed: unexpected error"
        try:
            outcome = await refresh_layer(layer, settings=settings, redis=redis)
        except Exception:  # a bug in one provider must not stop the others
            logger.exception("live layer refresh crashed", extra={"fields": {"provider": slug}})
        if outcome != "refreshed":
            await store.retry_poll_in(redis, slug, min(interval, RETRY_SECONDS))
        outcomes[slug] = outcome
    return outcomes


# --- reading ----------------------------------------------------------------------------


async def _read(layer: LiveLayer, settings: Settings, redis: Redis) -> tuple[dict[str, Any], Any]:
    """The fields every layer has, and its snapshot's item (None unless available)."""
    metadata = layer.provider.metadata
    fields: dict[str, Any] = {
        "status": LayerStatus.DISABLED,
        "provider": metadata.slug,
        "credit": LayerCredit(
            text=metadata.attribution.text,
            url=metadata.attribution.url,
            license=metadata.attribution.license,
        ),
        "fetched_at": None,
    }
    if poll_interval(layer, settings) is None:
        return fields, None
    fields["status"] = LayerStatus.WAITING
    snapshot = await store.load(redis, metadata.slug, layer.model)
    if snapshot is None:
        return fields, None
    return {
        **fields,
        "status": LayerStatus.AVAILABLE,
        "fetched_at": snapshot.fetched_at,
    }, snapshot.item


async def aurora_layer(settings: Settings, redis: Redis) -> AuroraLayer:
    fields, item = await _read(AURORA, settings, redis)
    return AuroraLayer(**fields, aurora=item)


async def city_weather_layer(settings: Settings, redis: Redis) -> CityWeatherLayer:
    fields, item = await _read(CITY_WEATHER, settings, redis)
    return CityWeatherLayer(**fields, weather=item)


def station_track(ephemeris: Ephemeris, now: datetime) -> StationTrack:
    """The path around ``now``; times the published trajectory does not cover are left out."""
    start = now.replace(second=0, microsecond=0) - TRACK_PAST
    times = [
        start + _TRACK_STEP * step for step in range((TRACK_PAST + TRACK_FUTURE) // _TRACK_STEP + 1)
    ]
    positions = [(at, position_at(ephemeris.states, at)) for at in times]
    return StationTrack(
        points=[ground_point(position, at) for at, position in positions if position is not None]
    )


async def station_layer(
    settings: Settings, redis: Redis, now: datetime | None = None
) -> StationLayer:
    fields, item = await _read(STATION, settings, redis)
    track = station_track(item, now or datetime.now(UTC)) if item is not None else None
    if track is not None and not track.points:
        # A trajectory that ended: there is no known position to show.
        fields.update(status=LayerStatus.WAITING, fetched_at=None)
        track = None
    return StationLayer(**fields, station=track)
