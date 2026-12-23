"""Live layer DTOs: what the providers normalize to, what is cached and what the API returns."""

from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, Field, HttpUrl

# The aurora grid: one value per whole degree.
AURORA_COLUMNS = 360  # longitudes 0 to 359 east
AURORA_ROWS = 181  # latitudes -90 to 90


class AuroraForecast(BaseModel):
    """NOAA's short-range aurora forecast for the whole Earth."""

    observed_at: AwareDatetime = Field(description="When the solar wind was measured")
    forecast_at: AwareDatetime = Field(description="The time the forecast is for")
    values: list[int] = Field(
        min_length=AURORA_COLUMNS * AURORA_ROWS,
        max_length=AURORA_COLUMNS * AURORA_ROWS,
        description=(
            "Aurora value (0 to 100) per whole degree: rows from latitude -90 to 90, "
            "each with longitudes 0 to 359 east"
        ),
    )


class StateVector(BaseModel):
    """Position (km) and velocity (km/s) in the EME2000 inertial frame."""

    at: AwareDatetime
    position: tuple[float, float, float]
    velocity: tuple[float, float, float]


class Ephemeris(BaseModel):
    """The part of NASA's predicted station trajectory that is kept."""

    states: list[StateVector] = Field(min_length=2)


class TrackPoint(BaseModel):
    at: AwareDatetime
    lat: float
    lon: float
    altitude_km: float


class StationTrack(BaseModel):
    """Where the International Space Station is over a stretch of time, one point a minute."""

    points: list[TrackPoint]


class CityWeather(BaseModel):
    name: str
    lat: float
    lon: float
    observed_at: AwareDatetime = Field(description="The time these model values are for")
    temperature_c: float
    weather_code: int = Field(description="WMO weather interpretation code")
    condition: str = Field(description="The code in words")
    is_day: bool


class CitiesWeather(BaseModel):
    cities: list[CityWeather]


class LayerStatus(StrEnum):
    AVAILABLE = "available"
    WAITING = "waiting"  # enabled, but no recent data: not fetched yet, or the source is failing
    DISABLED = "disabled"  # the provider is not enabled


class LayerCredit(BaseModel):
    text: str = Field(description="Show this wherever the layer is displayed")
    url: HttpUrl | None
    license: str


class _Layer(BaseModel):
    status: LayerStatus
    provider: str = Field(description="Slug of the provider, see `/providers/{slug}`")
    credit: LayerCredit
    fetched_at: AwareDatetime | None = Field(description="Null unless `available`")


class AuroraLayer(_Layer):
    aurora: AuroraForecast | None


class StationLayer(_Layer):
    station: StationTrack | None


class CityWeatherLayer(_Layer):
    weather: CitiesWeather | None
