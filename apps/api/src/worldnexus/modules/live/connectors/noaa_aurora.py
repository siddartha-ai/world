"""NOAA SWPC aurora forecast, the OVATION model (docs/data-sources/noaa-aurora.md)."""

from typing import Final

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from worldnexus.modules.live.schemas import AURORA_COLUMNS, AURORA_ROWS, AuroraForecast
from worldnexus.modules.sources import (
    AccessModel,
    AccessPolicy,
    Attribution,
    BaseProvider,
    FetchWindow,
    NormalizationError,
    ProviderDomain,
    ProviderKind,
    ProviderMetadata,
    RateWindow,
    RawRecord,
    SourceType,
)

SLUG: Final = "noaa-aurora"
FORECAST_URL: Final = "https://services.swpc.noaa.gov/json/ovation_aurora_latest.json"
_CELLS: Final = AURORA_COLUMNS * AURORA_ROWS


class _Ovation(BaseModel):
    model_config = ConfigDict(extra="allow")

    observation_time: AwareDatetime = Field(alias="Observation Time")
    forecast_time: AwareDatetime = Field(alias="Forecast Time")
    # [longitude, latitude, value]
    coordinates: list[tuple[int, int, int]] = Field(min_length=_CELLS, max_length=_CELLS)


class NoaaAuroraProvider(BaseProvider[AuroraForecast]):
    metadata = ProviderMetadata(
        slug=SLUG,
        name="NOAA aurora forecast",
        description="Where the aurora is likely in the next 30 to 90 minutes (OVATION model).",
        domain=ProviderDomain.WEATHER,
        publisher="NOAA Space Weather Prediction Center",
        homepage_url="https://www.spaceweather.gov/",
        documentation_url="https://www.spaceweather.gov/products/aurora-30-minute-forecast",
        terms_url="https://www.weather.gov/disclaimer",
        attribution=Attribution(
            text="Aurora forecast: NOAA Space Weather Prediction Center",
            url="https://www.spaceweather.gov/products/aurora-30-minute-forecast",
            license="Public domain (U.S. Government work)",
            license_url="https://www.weather.gov/disclaimer",
        ),
        access=AccessPolicy(
            model=AccessModel.OPEN,
            rate_limits=(
                RateWindow(requests=4, period_seconds=60),
                RateWindow(requests=300, period_seconds=86_400),
            ),
            notes="No documented limit. The budget is WorldNexus's own, to be a polite client.",
        ),
        allowed_hosts=frozenset({"services.swpc.noaa.gov"}),
        review_doc="docs/data-sources/noaa-aurora.md",
        kind=ProviderKind.FEED,
        source_type=SourceType.OFFICIAL,
        poll_interval_seconds=600,
    )

    async def fetch(self, window: FetchWindow) -> list[RawRecord]:
        # Always the latest forecast; ``window`` does not apply.
        data = await self.http.get_json(FORECAST_URL)
        forecast = self.validate(_Ovation, data)
        return [
            RawRecord(
                external_id=forecast.forecast_time.isoformat(),
                payload=data if isinstance(data, dict) else {},
                source_url=FORECAST_URL,
                published_at=forecast.observation_time,
            )
        ]

    def normalize(self, record: RawRecord) -> AuroraForecast:
        forecast = _Ovation.model_validate(record.payload)
        values = [-1] * _CELLS
        for lon, lat, value in forecast.coordinates:
            if not (0 <= lon < AURORA_COLUMNS and -90 <= lat <= 90 and 0 <= value <= 100):
                raise NormalizationError(self.slug, "a grid cell is out of range")
            values[(lat + 90) * AURORA_COLUMNS + lon] = value
        if -1 in values:
            raise NormalizationError(self.slug, "the grid lists a cell twice and misses another")
        return AuroraForecast(
            observed_at=forecast.observation_time,
            forecast_at=forecast.forecast_time,
            values=values,
        )
