"""Open-Meteo daily forecasts for configured places (docs/data-sources/open-meteo.md).

One request fetches the daily forecast for every configured place. Each
place-day becomes one raw record (the provider's values for that day, in the
provider's own structure, plus the request that produced them).

A forecast day becomes a ``weather`` event only when Open-Meteo's own daily
``weather_code`` (WMO code, "the most severe weather condition on a given
day") is one of the heavy or violent conditions listed in ``HAZARD_CODES``.
Every other day is stored as data and produces no event: WorldNexus does not
invent hazards from thresholds of its own. When a later forecast drops the
hazard for a day, the pipeline retracts that day's event.

Days are requested in GMT, so each day is exactly ``[00:00Z, 24:00Z)``.
"""

from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Any, Final, Self
from urllib.parse import urlencode

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_settings import NoDecode

from worldnexus.modules.events.connectors._common import origin, record_key
from worldnexus.modules.events.schemas import CanonicalEvent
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
    ProviderSettings,
    RateWindow,
    RawRecord,
    SourceType,
)

SLUG: Final = "open-meteo"
FORECAST_URL: Final = "https://api.open-meteo.com/v1/forecast"
DAILY_VARIABLES: Final = (
    "weather_code",
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "snowfall_sum",
    "wind_gusts_10m_max",
)
MAX_LOCATIONS: Final = 100
# Request bookkeeping stored next to the provider's values; not provider data.
REQUEST_KEY: Final = "_worldnexus_request"

# WMO weather interpretation codes (as documented by Open-Meteo) that describe
# heavy or violent conditions -> (subcategory, the code's WMO description).
HAZARD_CODES: Final[dict[int, tuple[str | None, str]]] = {
    65: ("heavy-precipitation", "Heavy rain"),
    67: ("heavy-precipitation", "Heavy freezing rain"),
    75: ("heavy-precipitation", "Heavy snow fall"),
    82: ("heavy-precipitation", "Violent rain showers"),
    86: ("heavy-precipitation", "Heavy snow showers"),
    96: ("severe-thunderstorm", "Thunderstorm with slight hail"),
    99: ("severe-thunderstorm", "Thunderstorm with heavy hail"),
}


class ForecastPlace(BaseModel):
    """A place to forecast: ``name|lat|lon`` or ``name|lat|lon|country`` in configuration."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1, max_length=100, pattern=r"^[^|;\n]+$")
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(ge=-180, le=180, allow_inf_nan=False)
    # ISO 3166-1 alpha-2. Without it the event names no country: it is never guessed.
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")

    @property
    def key(self) -> str:
        return f"{self.lat:.4f},{self.lon:.4f}"


# Configuration, not data: large population centres on every inhabited
# continent, so a fresh install shows the pipeline working. Replace with
# PROVIDER_OPEN_METEO_LOCATIONS. City-centre coordinates, WGS 84.
DEFAULT_PLACES: Final = (
    ForecastPlace(name="Tokyo", lat=35.6895, lon=139.6917, country="JP"),
    ForecastPlace(name="Delhi", lat=28.6139, lon=77.2090, country="IN"),
    ForecastPlace(name="Shanghai", lat=31.2304, lon=121.4737, country="CN"),
    ForecastPlace(name="Dhaka", lat=23.8103, lon=90.4125, country="BD"),
    ForecastPlace(name="Manila", lat=14.5995, lon=120.9842, country="PH"),
    ForecastPlace(name="Jakarta", lat=-6.2088, lon=106.8456, country="ID"),
    ForecastPlace(name="Sydney", lat=-33.8688, lon=151.2093, country="AU"),
    ForecastPlace(name="Cairo", lat=30.0444, lon=31.2357, country="EG"),
    ForecastPlace(name="Lagos", lat=6.5244, lon=3.3792, country="NG"),
    ForecastPlace(name="Nairobi", lat=-1.2921, lon=36.8219, country="KE"),
    ForecastPlace(name="London", lat=51.5074, lon=-0.1278, country="GB"),
    ForecastPlace(name="Istanbul", lat=41.0082, lon=28.9784, country="TR"),
    ForecastPlace(name="New York", lat=40.7128, lon=-74.0060, country="US"),
    ForecastPlace(name="Houston", lat=29.7604, lon=-95.3698, country="US"),
    ForecastPlace(name="Mexico City", lat=19.4326, lon=-99.1332, country="MX"),
    ForecastPlace(name="São Paulo", lat=-23.5505, lon=-46.6333, country="BR"),
    ForecastPlace(name="Buenos Aires", lat=-34.6037, lon=-58.3816, country="AR"),
)


def parse_places(value: str) -> tuple[ForecastPlace, ...]:
    """Parse ``"Tokyo|35.6895|139.6917|JP;Delhi|28.6139|77.2090"`` (the country is optional)."""
    places: list[ForecastPlace] = []
    for part in value.split(";"):
        item = part.strip()
        if not item:
            continue
        fields = [field.strip() for field in item.split("|")]
        if len(fields) not in {3, 4}:
            msg = f"place must look like name|lat|lon or name|lat|lon|country, got {item!r}"
            raise ValueError(msg)
        name, lat, lon = fields[:3]
        country = fields[3].upper() if len(fields) == 4 else None
        places.append(
            ForecastPlace(name=name, lat=float(lat), lon=float(lon), country=country or None)
        )
    if not places:
        raise ValueError("list at least one name|lat|lon place")
    return tuple(places)


class OpenMeteoSettings(ProviderSettings):
    # PROVIDER_OPEN_METEO_LOCATIONS: "name|lat|lon|country;name|lat|lon"
    locations: Annotated[tuple[ForecastPlace, ...], NoDecode] = Field(
        default=DEFAULT_PLACES, min_length=1, max_length=MAX_LOCATIONS
    )
    # PROVIDER_OPEN_METEO_FORECAST_DAYS: 1-16 (Open-Meteo's documented range).
    forecast_days: int = Field(default=7, ge=1, le=16)

    @field_validator("locations", mode="before")
    @classmethod
    def _parse_locations(cls, value: object) -> object:
        return parse_places(value) if isinstance(value, str) else value

    @model_validator(mode="after")
    def _distinct(self) -> Self:
        keys = [place.key for place in self.locations]
        if len(keys) != len(set(keys)):
            raise ValueError("a location is listed twice")
        return self


# --- the documented response format (validated) -----------------------------------


class _Daily(BaseModel):
    model_config = ConfigDict(extra="allow")

    time: list[date] = Field(max_length=16)
    weather_code: list[int | None]
    temperature_2m_max: list[float | None]
    temperature_2m_min: list[float | None]
    precipitation_sum: list[float | None]
    snowfall_sum: list[float | None]
    wind_gusts_10m_max: list[float | None]

    @model_validator(mode="after")
    def _same_length(self) -> Self:
        size = len(self.time)
        for name in DAILY_VARIABLES:
            if len(getattr(self, name)) != size:
                msg = f"daily.{name} has a different length from daily.time"
                raise ValueError(msg)
        return self


class _Forecast(BaseModel):
    model_config = ConfigDict(extra="allow")

    latitude: float
    longitude: float
    utc_offset_seconds: int
    timezone: str
    elevation: float | None = None
    daily_units: dict[str, str]
    daily: _Daily


class _DayRecord(BaseModel):
    """The payload of one place-day record, as stored."""

    latitude: float
    longitude: float
    elevation: float | None = None
    daily_units: dict[str, str]
    daily: _Daily
    request: ForecastPlace = Field(alias=REQUEST_KEY)


class OpenMeteoProvider(BaseProvider[CanonicalEvent | None]):
    settings_model = OpenMeteoSettings
    metadata = ProviderMetadata(
        slug=SLUG,
        name="Open-Meteo weather forecast",
        description="Daily weather forecasts for configured places from the Open-Meteo API.",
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
            # Free tier: < 600/minute, 5,000/hour, 10,000/day, 300,000/month,
            # non-commercial use only. WorldNexus needs one request per poll.
            rate_limits=(
                RateWindow(requests=10, period_seconds=60),
                RateWindow(requests=100, period_seconds=3_600),
                RateWindow(requests=1_000, period_seconds=86_400),
            ),
            notes=(
                "Free API without key for non-commercial use only: under 10,000 calls a day, "
                "5,000 an hour and 600 a minute. Commercial use needs a paid plan."
            ),
            pricing_url="https://open-meteo.com/en/pricing",
        ),
        allowed_hosts=frozenset({"api.open-meteo.com"}),
        review_doc="docs/data-sources/open-meteo.md",
        kind=ProviderKind.API,
        source_type=SourceType.PRIMARY,
        poll_interval_seconds=3_600,
    )

    @property
    def settings(self) -> OpenMeteoSettings:
        settings = self.config.settings
        return settings if isinstance(settings, OpenMeteoSettings) else OpenMeteoSettings()

    def _params(self, places: tuple[ForecastPlace, ...]) -> dict[str, str | int]:
        return {
            "latitude": ",".join(f"{place.lat:.4f}" for place in places),
            "longitude": ",".join(f"{place.lon:.4f}" for place in places),
            "daily": ",".join(DAILY_VARIABLES),
            "timezone": "GMT",
            "forecast_days": self.settings.forecast_days,
        }

    async def fetch(self, window: FetchWindow) -> list[RawRecord]:
        # Forecasts always start today; ``window`` does not apply.
        self.covers_from(datetime.combine(self.now().astimezone(UTC).date(), time(0), tzinfo=UTC))
        places = self.settings.locations
        data = await self.http.get_json(FORECAST_URL, params=self._params(places))
        # One place answers with an object, several with a list in request order.
        items = data if isinstance(data, list) else [data]
        if len(items) != len(places):
            raise InvalidResponseError(
                self.slug, f"asked for {len(places)} places, got {len(items)} forecasts"
            )
        records: list[RawRecord] = []
        for place, item in zip(places, items, strict=True):
            forecast = self.validate(_Forecast, item)
            if forecast.utc_offset_seconds != 0:
                raise InvalidResponseError(self.slug, "asked for GMT days, got another time zone")
            raw = item if isinstance(item, dict) else {}
            daily = raw.get("daily", {})
            for index, day in enumerate(forecast.daily.time):
                payload: dict[str, Any] = {
                    key: raw[key]
                    for key in (
                        "latitude",
                        "longitude",
                        "elevation",
                        "timezone",
                        "utc_offset_seconds",
                        "daily_units",
                    )
                    if key in raw
                }
                payload["daily"] = {name: [values[index]] for name, values in daily.items()}
                payload[REQUEST_KEY] = place.model_dump(exclude_none=True)
                records.append(
                    RawRecord(
                        external_id=f"{place.key}:{day.isoformat()}",
                        payload=payload,
                        source_url=f"{FORECAST_URL}?{urlencode(self._params((place,)))}",
                    )
                )
        return records

    def normalize(self, record: RawRecord) -> CanonicalEvent | None:
        day_record = _DayRecord.model_validate(record.payload)
        daily = day_record.daily
        code = daily.weather_code[0]
        if code not in HAZARD_CODES:
            return None  # a forecast day without a heavy or violent condition: data, not an event
        subcategory, description = HAZARD_CODES[code]
        place = day_record.request
        day = daily.time[0]
        start = datetime.combine(day, time(0), tzinfo=UTC)
        now = self.now()
        units = day_record.daily_units
        values = {
            name: getattr(daily, name)[0] for name in DAILY_VARIABLES if name != "weather_code"
        }
        return CanonicalEvent.model_validate(
            {
                "title": f"Forecast: {description.lower()} in {place.name} on {day.isoformat()}",
                "description": (
                    f"Open-Meteo forecasts WMO weather code {code} ({description}) as the most "
                    f"severe condition in {place.name} on {day.isoformat()} (UTC day). "
                    "This is a model forecast, not an observation or an official warning."
                ),
                "category": "weather",
                "subcategory": subcategory,
                "status": "active",
                "occurred_at": start,
                "occurred_until": start + timedelta(days=1),
                "first_seen_at": now,
                "last_updated_at": now,
                "location": {
                    "lat": place.lat,
                    "lon": place.lon,
                    "precision": "city",
                    "place_name": place.name,
                },
                "country_code": place.country,
                "source_records": origin(self.slug, record.external_id),
                "evidence": [
                    {
                        "kind": "dataset",
                        "uri": str(record.source_url),
                        "title": f"Open-Meteo daily forecast for {place.name}",
                        "publisher": "Open-Meteo",
                        "from_record": record_key(self.slug, record.external_id),
                    }
                ]
                if record.source_url
                else [],
                "attributes": {
                    "forecast": True,
                    "wmo_weather_code": code,
                    "model_grid_lat": day_record.latitude,
                    "model_grid_lon": day_record.longitude,
                    **{
                        name: {"value": value, "unit": units.get(name)}
                        for name, value in values.items()
                        if value is not None
                    },
                },
            }
        )


__all__ = ["HAZARD_CODES", "ForecastPlace", "OpenMeteoProvider", "OpenMeteoSettings"]
