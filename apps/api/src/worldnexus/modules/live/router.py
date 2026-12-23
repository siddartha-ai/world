"""Live layer routes. HTTP concerns only."""

from fastapi import APIRouter, Response

from worldnexus.api.dependencies import RedisDep, SettingsDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.modules.live import service
from worldnexus.modules.live.schemas import AuroraLayer, CityWeatherLayer, StationLayer

router = APIRouter(prefix="/live", tags=["live"])

_CACHE = "public, max-age=60"


@router.get("/aurora", summary="Aurora forecast")
async def get_aurora(
    settings: SettingsDep, redis: RedisDep, response: Response
) -> ApiResponse[AuroraLayer]:
    """NOAA's latest short-range aurora forecast as a one-degree grid. `status` says
    whether there is one; nothing is estimated when there is not."""
    response.headers["Cache-Control"] = _CACHE
    return envelope(await service.aurora_layer(settings, redis))


@router.get("/station", summary="Space station path")
async def get_station(
    settings: SettingsDep, redis: RedisDep, response: Response
) -> ApiResponse[StationLayer]:
    """The International Space Station's path from 46 minutes ago to 93 minutes ahead, one
    point a minute, from NASA's predicted trajectory."""
    response.headers["Cache-Control"] = _CACHE
    return envelope(await service.station_layer(settings, redis))


@router.get("/weather", summary="Current weather in large cities")
async def get_city_weather(
    settings: SettingsDep, redis: RedisDep, response: Response
) -> ApiResponse[CityWeatherLayer]:
    """Current temperature and conditions in large cities, from Open-Meteo's weather
    models (not station measurements)."""
    response.headers["Cache-Control"] = _CACHE
    return envelope(await service.city_weather_layer(settings, redis))
