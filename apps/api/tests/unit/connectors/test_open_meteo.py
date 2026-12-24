"""Open-Meteo connector, against a SYNTHETIC response (see tests/fixtures/open-meteo/README.md)."""

import copy
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest

from tests.unit.connectors.conftest import ConnectorHarness, Handler, fixture_json
from worldnexus.modules.events.connectors.open_meteo import (
    DEFAULT_PLACES,
    ForecastPlace,
    OpenMeteoProvider,
    OpenMeteoSettings,
    parse_places,
)
from worldnexus.modules.sources import FetchWindow, InvalidResponseError

pytestmark = pytest.mark.anyio

BODY: list[dict[str, Any]] = fixture_json("open-meteo", "synthetic-forecast.json")
PLACES = "FIXTURE Atlantic|0.5|-25.0;FIXTURE Pacific|-40.0|-120.0"


def serve(body: object, status: int = 200) -> Handler:
    return lambda request: httpx2.Response(status, json=body)


@pytest.fixture(autouse=True)
def places(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PROVIDER_OPEN_METEO_LOCATIONS", PLACES)


async def collect(harness: ConnectorHarness, body: object):  # type: ignore[no-untyped-def]
    provider = harness.build(OpenMeteoProvider, serve(body))
    async with provider:
        return await provider.collect(FetchWindow())


async def test_one_request_covers_every_place(harness: ConnectorHarness) -> None:
    await collect(harness, BODY)
    assert len(harness.requests) == 1
    query = parse_qs(urlsplit(str(harness.requests[0].url)).query)
    assert query["latitude"] == ["0.5000,-40.0000"]
    assert query["longitude"] == ["-25.0000,-120.0000"]
    assert query["timezone"] == ["GMT"]
    assert query["forecast_days"] == ["7"]
    assert "weather_code" in query["daily"][0]


async def test_each_place_day_is_a_record_and_only_hazards_are_events(
    harness: ConnectorHarness,
) -> None:
    result = await collect(harness, BODY)

    assert [r.external_id for r in result.records] == [
        "0.5000,-25.0000:2026-12-18",
        "0.5000,-25.0000:2026-12-19",
        "0.5000,-25.0000:2026-12-20",
        "-40.0000,-120.0000:2026-12-18",
        "-40.0000,-120.0000:2026-12-19",
        "-40.0000,-120.0000:2026-12-20",
    ]
    assert result.rejected == []
    events = {i.record.external_id: i.item for i in result.normalized}
    hazards = {key: e for key, e in events.items() if e is not None}
    # 65 heavy rain and 99 thunderstorm with heavy hail; 3, 0, 61 and a missing code are not.
    assert sorted(hazards) == ["0.5000,-25.0000:2026-12-19", "0.5000,-25.0000:2026-12-20"]

    rain = hazards["0.5000,-25.0000:2026-12-19"]
    assert rain.title == "Forecast: heavy rain in FIXTURE Atlantic on 2026-12-19"
    assert (rain.category.value, rain.subcategory) == ("weather", "heavy-precipitation")
    assert rain.occurred_at == datetime(2026, 12, 19, tzinfo=UTC)
    assert rain.occurred_until == datetime(2026, 12, 20, tzinfo=UTC)
    assert rain.severity.level.value == "unknown"
    assert rain.location is not None
    assert rain.location.place_name == "FIXTURE Atlantic"
    assert rain.attributes["precipitation_sum"] == {"value": 40.0, "unit": "mm"}
    assert rain.attributes["forecast"] is True

    storm = hazards["0.5000,-25.0000:2026-12-20"]
    assert storm.subcategory == "severe-thunderstorm"

    record = result.records[1]
    assert record.payload["daily"]["weather_code"] == [65]
    assert record.payload["daily"]["time"] == ["2026-12-19"]
    assert record.payload["_worldnexus_request"] == {
        "name": "FIXTURE Atlantic",
        "lat": 0.5,
        "lon": -25.0,
    }
    assert str(record.source_url).startswith("https://api.open-meteo.com/v1/forecast?")


async def test_a_single_place_answer_is_an_object(
    harness: ConnectorHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_OPEN_METEO_LOCATIONS", "FIXTURE Atlantic|0.5|-25.0")
    result = await collect(harness, BODY[0])
    assert len(result.records) == 3


async def test_answer_count_must_match_the_places(harness: ConnectorHarness) -> None:
    with pytest.raises(InvalidResponseError, match="2 places"):
        await collect(harness, BODY[:1])


async def test_non_gmt_days_are_refused(harness: ConnectorHarness) -> None:
    body = copy.deepcopy(BODY)
    body[0]["utc_offset_seconds"] = 3600
    with pytest.raises(InvalidResponseError, match="GMT"):
        await collect(harness, body)


async def test_ragged_daily_arrays_are_an_invalid_response(harness: ConnectorHarness) -> None:
    body = copy.deepcopy(BODY)
    body[1]["daily"]["weather_code"] = [0]
    with pytest.raises(InvalidResponseError):
        await collect(harness, body)


async def test_error_answer_fails_the_fetch(harness: ConnectorHarness) -> None:
    provider = harness.build(
        OpenMeteoProvider, serve({"error": True, "reason": "Cannot initialize"}, status=400)
    )
    async with provider:
        with pytest.raises(Exception, match="HTTP 400"):
            await provider.collect(FetchWindow())


def test_places_setting() -> None:
    assert parse_places("A|1|2; B | -3.5 | 4 ;") == (
        ForecastPlace(name="A", lat=1, lon=2),
        ForecastPlace(name="B", lat=-3.5, lon=4),
    )
    with pytest.raises(ValueError, match="name\\|lat\\|lon"):
        parse_places("A|1")
    with pytest.raises(ValueError):
        parse_places("A|95|0")
    assert parse_places("Sydney|-33.8688|151.2093|au")[0].country == "AU"
    with pytest.raises(ValueError):
        parse_places("A|1|2|Australia")
    assert len(DEFAULT_PLACES) >= 10
    assert all(place.country for place in DEFAULT_PLACES)


async def test_a_forecast_names_the_configured_places_country(
    harness: ConnectorHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_OPEN_METEO_LOCATIONS", "FIXTURE A|0.5|-25|BR;FIXTURE B|-40|-120")
    result = await collect(harness, BODY)
    events = [i.item for i in result.normalized if i.item is not None]
    assert {e.country_code for e in events} == {"BR"}
    assert result.records[0].payload["_worldnexus_request"]["country"] == "BR"
    assert "country" not in result.records[3].payload["_worldnexus_request"]


def test_duplicate_places_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PROVIDER_OPEN_METEO_LOCATIONS", "A|1|2;B|1|2")
    with pytest.raises(ValueError, match="twice"):
        OpenMeteoSettings(_env_prefix="PROVIDER_OPEN_METEO_")
