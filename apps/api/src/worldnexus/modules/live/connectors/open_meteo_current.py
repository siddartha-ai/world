"""Open-Meteo current weather for large cities (docs/data-sources/open-meteo-current.md)."""

from datetime import UTC, datetime
from typing import Annotated, Any, Final

from pydantic import BaseModel, ConfigDict, Field

from worldnexus.modules.live.schemas import CitiesWeather, CityWeather
from worldnexus.modules.sources import (
    AccessModel,
    AccessPolicy,
    Attribution,
    BaseProvider,
    FetchWindow,
    InvalidResponseError,
    ProviderDomain,
    ProviderKind,
    ProviderMetadata,
    RateWindow,
    RawRecord,
    SourceType,
)

SLUG: Final = "open-meteo-current"
FORECAST_URL: Final = "https://api.open-meteo.com/v1/forecast"

# Configuration, not data: large, well-spread cities that the globe also names.
# Names and coordinates (WGS 84) as in Natural Earth's populated places.
CITIES: Final[tuple[tuple[str, float, float], ...]] = (
    ("Tokyo", 35.69, 139.75),
    ("Beijing", 39.93, 116.39),
    ("Shanghai", 31.22, 121.43),
    ("Hong Kong", 22.3, 114.19),
    ("Seoul", 37.57, 127.0),
    ("Manila", 14.6, 120.98),
    ("Jakarta", -6.17, 106.83),
    ("Singapore", 1.29, 103.85),
    ("Bangkok", 13.75, 100.52),
    ("New Delhi", 28.6, 77.2),
    ("Mumbai", 19.02, 72.86),
    ("Dhaka", 23.72, 90.41),
    ("Karachi", 24.87, 66.99),
    ("Tehran", 35.67, 51.42),
    ("Dubai", 25.23, 55.28),
    ("Riyadh", 24.64, 46.77),
    ("Istanbul", 41.11, 29.01),
    ("Moscow", 55.75, 37.62),
    ("Berlin", 52.52, 13.4),
    ("Paris", 48.87, 2.33),
    ("London", 51.5, -0.12),
    ("Madrid", 40.4, -3.68),
    ("Rome", 41.9, 12.48),
    ("Stockholm", 59.35, 18.1),
    ("Cairo", 30.05, 31.25),
    ("Lagos", 6.44, 3.39),
    ("Nairobi", -1.28, 36.82),
    ("Johannesburg", -26.17, 28.03),
    ("Cape Town", -33.92, 18.43),
    ("Sydney", -33.92, 151.18),
    ("Perth", -31.95, 115.84),
    ("Auckland", -36.85, 174.76),
    ("New York", 40.75, -73.98),
    ("Los Angeles", 33.99, -118.18),
    ("Chicago", 41.83, -87.75),
    ("Toronto", 43.7, -79.42),
    ("Mexico City", 19.44, -99.13),
    ("Bogota", 4.6, -74.08),
    ("Lima", -12.05, -77.05),
    ("Rio de Janeiro", -22.93, -43.23),
    ("Buenos Aires", -34.6, -58.4),
    ("Santiago", -33.45, -70.67),
)

# WMO weather interpretation codes as Open-Meteo documents them, in short words.
CONDITIONS: Final[dict[int, str]] = {
    0: "Clear",
    1: "Mostly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Freezing fog",
    51: "Light drizzle",
    53: "Drizzle",
    55: "Heavy drizzle",
    56: "Freezing drizzle",
    57: "Freezing drizzle",
    61: "Light rain",
    63: "Rain",
    65: "Heavy rain",
    66: "Freezing rain",
    67: "Freezing rain",
    71: "Light snow",
    73: "Snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Light showers",
    81: "Showers",
    82: "Violent showers",
    85: "Snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with hail",
    99: "Thunderstorm with hail",
}


class _Current(BaseModel):
    model_config = ConfigDict(extra="allow")

    time: Annotated[int, Field(gt=0)]  # unix time, as requested
    temperature_2m: float = Field(ge=-100, le=70)
    weather_code: int
    is_day: bool


class _Place(BaseModel):
    model_config = ConfigDict(extra="allow")

    current: _Current


class _Answer(BaseModel):
    places: list[_Place]


class OpenMeteoCurrentProvider(BaseProvider[CitiesWeather]):
    metadata = ProviderMetadata(
        slug=SLUG,
        name="Open-Meteo current weather",
        description="Current temperature and conditions in large cities, from weather models.",
        domain=ProviderDomain.WEATHER,
        publisher="Open-Meteo",
        homepage_url="https://open-meteo.com/",
        documentation_url="https://open-meteo.com/en/docs",
        terms_url="https://open-meteo.com/en/terms",
        attribution=Attribution(
            text="Weather data by Open-Meteo.com",
            url="https://open-meteo.com/",
            license="CC BY 4.0",
            license_url="https://creativecommons.org/licenses/by/4.0/",
        ),
        access=AccessPolicy(
            model=AccessModel.OPEN,
            rate_limits=(
                RateWindow(requests=2, period_seconds=60),
                RateWindow(requests=60, period_seconds=86_400),
            ),
            notes=(
                "Free API without key for non-commercial use only: under 10,000 calls a day. "
                f"Each city may count as a call, so one request here is up to {len(CITIES)} calls. "
                "Commercial use needs a paid plan."
            ),
            pricing_url="https://open-meteo.com/en/pricing",
        ),
        allowed_hosts=frozenset({"api.open-meteo.com"}),
        review_doc="docs/data-sources/open-meteo-current.md",
        kind=ProviderKind.API,
        source_type=SourceType.PRIMARY,
        poll_interval_seconds=1_800,
    )

    async def fetch(self, window: FetchWindow) -> list[RawRecord]:
        # Always the current conditions; ``window`` does not apply.
        params: dict[str, str] = {
            "latitude": ",".join(str(lat) for _, lat, _ in CITIES),
            "longitude": ",".join(str(lon) for _, _, lon in CITIES),
            "current": "temperature_2m,weather_code,is_day",
            "timeformat": "unixtime",
            "timezone": "GMT",
        }
        data = await self.http.get_json(FORECAST_URL, params=params)
        # The answer lists the places in request order.
        if not isinstance(data, list) or len(data) != len(CITIES):
            raise InvalidResponseError(self.slug, f"expected {len(CITIES)} places")
        payload: dict[str, Any] = {"places": data}
        self.validate(_Answer, payload)
        return [RawRecord(external_id="current", payload=payload, source_url=FORECAST_URL)]

    def normalize(self, record: RawRecord) -> CitiesWeather:
        places = _Answer.model_validate(record.payload).places
        return CitiesWeather(
            cities=[
                CityWeather(
                    name=name,
                    lat=lat,
                    lon=lon,
                    observed_at=datetime.fromtimestamp(place.current.time, tz=UTC),
                    temperature_c=place.current.temperature_2m,
                    weather_code=place.current.weather_code,
                    condition=CONDITIONS[place.current.weather_code],
                    is_day=place.current.is_day,
                )
                for (name, lat, lon), place in zip(CITIES, places, strict=True)
                if place.current.weather_code in CONDITIONS
            ]
        )
