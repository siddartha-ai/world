"""The live layers' connectors, against recorded responses and broken variants of them."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx2
import pytest

from tests.unit.connectors.conftest import FIXTURES, ConnectorHarness, harness
from worldnexus.modules.live.connectors.nasa_iss import NasaIssProvider
from worldnexus.modules.live.connectors.noaa_aurora import NoaaAuroraProvider
from worldnexus.modules.live.connectors.open_meteo_current import (
    CITIES,
    CONDITIONS,
    OpenMeteoCurrentProvider,
)
from worldnexus.modules.live.orbit import ground_point, position_at
from worldnexus.modules.sources import BaseProvider, FetchWindow, InvalidResponseError

__all__ = ["harness"]  # the shared fixture
pytestmark = pytest.mark.anyio


def recorded(slug: str) -> bytes:
    folder: Path = next((FIXTURES / slug / "recorded").iterdir())
    return (folder / "001.body").read_bytes()


async def collect(harness: ConnectorHarness, provider: type[BaseProvider[Any]], body: bytes) -> Any:
    built = harness.build(provider, lambda request: httpx2.Response(200, content=body))
    async with built:
        return await built.collect(FetchWindow())


# --- aurora -------------------------------------------------------------------------


async def test_aurora_grid_keeps_every_cell_in_its_place(harness: ConnectorHarness) -> None:
    body = recorded("noaa-aurora")
    result = await collect(harness, NoaaAuroraProvider, body)
    forecast = result.normalized[0].item
    source = {(lon, lat): value for lon, lat, value in json.loads(body)["coordinates"]}
    for lon, lat in ((0, -90), (0, 90), (359, 90), (200, 65), (17, -70)):
        assert forecast.values[(lat + 90) * 360 + lon] == source[lon, lat]
    assert sum(forecast.values) == sum(source.values())
    assert forecast.forecast_at > forecast.observed_at


@pytest.mark.parametrize("cell", [[0, 91, 5], [0, 0, 101], [1, -90, 3]])
async def test_aurora_grid_with_a_wrong_cell_is_rejected(
    harness: ConnectorHarness, cell: list[int]
) -> None:
    data = json.loads(recorded("noaa-aurora"))
    data["coordinates"][0] = cell  # out of range, or (1, -90) twice and (0, -90) missing
    result = await collect(harness, NoaaAuroraProvider, json.dumps(data).encode())
    assert result.normalized == []
    assert len(result.rejected) == 1


async def test_incomplete_aurora_grid_is_an_invalid_response(harness: ConnectorHarness) -> None:
    data = json.loads(recorded("noaa-aurora"))
    data["coordinates"].pop()
    with pytest.raises(InvalidResponseError):
        await collect(harness, NoaaAuroraProvider, json.dumps(data).encode())


# --- space station ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("at", "lon"),
    # NASA's own figures, from the comments in the recorded file ("asc. node ... LAN(DEG)").
    [("2026-12-18T13:05:57.696", -176.01277), ("2027-01-02T10:32:19.652", 133.92222)],
)
async def test_station_crosses_the_equator_where_nasa_says(
    harness: ConnectorHarness, at: str, lon: float
) -> None:
    moment = datetime.fromisoformat(at).replace(tzinfo=UTC)
    harness.now = moment
    result = await collect(harness, NasaIssProvider, recorded("nasa-iss"))
    position = position_at(result.normalized[0].item.states, moment)
    assert position is not None
    point = ground_point(position, moment)
    assert point.lat == pytest.approx(0, abs=0.01)
    assert point.lon == pytest.approx(lon, abs=0.01)
    assert 400 < point.altitude_km < 440


async def test_station_positions_between_states_are_interpolated(
    harness: ConnectorHarness,
) -> None:
    harness.now = datetime(2026, 12, 23, 18, tzinfo=UTC)
    result = await collect(harness, NasaIssProvider, recorded("nasa-iss"))
    states = result.normalized[0].item.states
    # Leave a published state out and compare the interpolated position with it.
    left_out = states[3]
    guess = position_at([*states[:3], *states[4:]], left_out.at)
    assert guess is not None
    # An eight-minute gap; the real four-minute one is 16 times more accurate.
    assert guess == pytest.approx(left_out.position, abs=5)
    assert position_at(states, states[0].at - timedelta(seconds=1)) is None
    assert position_at(states, states[-1].at) == states[-1].position
    assert position_at(states, states[-1].at + timedelta(seconds=1)) is None


async def test_station_trajectory_is_rejected_when_it_cannot_be_trusted(
    harness: ConnectorHarness,
) -> None:
    body = recorded("nasa-iss")
    harness.now = datetime(2026, 12, 23, 18, tzinfo=UTC)
    other_frame = body.replace(b"EME2000", b"ITRF2000")
    assert (await collect(harness, NasaIssProvider, other_frame)).normalized == []
    with pytest.raises(InvalidResponseError):
        await collect(harness, NasaIssProvider, b"<html>moved</html>")
    harness.now = datetime(2027, 3, 1, tzinfo=UTC)  # long after the file ends
    assert (await collect(harness, NasaIssProvider, body)).normalized == []


# --- city weather: SYNTHETIC answers, not weather ---------------------------------------


def synthetic_weather(code: int = 3) -> list[dict[str, Any]]:
    current = {"time": 1_800_000_000, "temperature_2m": 1.5, "weather_code": code, "is_day": 1}
    return [{"latitude": 0.0, "longitude": 0.0, "current": dict(current)} for _ in CITIES]


async def test_city_weather_follows_the_request_order(harness: ConnectorHarness) -> None:
    data = synthetic_weather()
    data[1]["current"]["temperature_2m"] = -7.0
    data[2]["current"]["weather_code"] = 1234  # unknown: left out, not guessed
    result = await collect(harness, OpenMeteoCurrentProvider, json.dumps(data).encode())
    cities = result.normalized[0].item.cities
    assert [city.name for city in cities[:3]] == [CITIES[0][0], CITIES[1][0], CITIES[3][0]]
    assert cities[1].temperature_c == -7.0
    assert cities[0].condition == CONDITIONS[3]
    assert cities[0].observed_at == datetime.fromtimestamp(1_800_000_000, tz=UTC)
    params = harness.requests[0].url.params
    assert len(params["latitude"].split(",")) == len(CITIES)


async def test_city_weather_with_missing_places_is_invalid(harness: ConnectorHarness) -> None:
    with pytest.raises(InvalidResponseError):
        await collect(
            harness, OpenMeteoCurrentProvider, json.dumps(synthetic_weather()[1:]).encode()
        )
