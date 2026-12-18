"""USGS earthquakes connector, against a SYNTHETIC feed (fixtures/usgs-earthquakes/README.md)."""

import copy
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx2
import pytest

from tests.unit.connectors.conftest import ConnectorHarness, Handler, fixture_json
from worldnexus.modules.events.connectors.usgs_earthquakes import UsgsEarthquakesProvider
from worldnexus.modules.sources import FetchWindow, InvalidResponseError

pytestmark = pytest.mark.anyio

FEED: dict[str, Any] = fixture_json("usgs-earthquakes", "synthetic-feed.json")
DEFAULT_URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_day.geojson"


def serve(body: object, status: int = 200) -> Handler:
    return lambda request: httpx2.Response(status, json=body)


async def collect(harness: ConnectorHarness, body: object, status: int = 200):  # type: ignore[no-untyped-def]
    provider = harness.build(UsgsEarthquakesProvider, serve(body, status))
    async with provider:
        return await provider.collect(FetchWindow())


async def test_features_become_records_and_earthquakes_become_events(
    harness: ConnectorHarness,
) -> None:
    result = await collect(harness, FEED)

    assert str(harness.requests[0].url) == DEFAULT_URL
    assert [r.external_id for r in result.records] == ["fx0001", "fx0002", "fx0003", "fx0004"]
    assert result.rejected == []
    events = {item.record.external_id: item.item for item in result.normalized}
    # A quarry blast and a deleted feature are stored but describe no earthquake.
    assert events["fx0003"] is None
    assert events["fx0004"] is None

    strong = events["fx0001"]
    assert strong is not None
    assert strong.title == "FIXTURE M 6.1 - ocean test point"
    assert (strong.category.value, strong.subcategory) == ("natural-disaster", "earthquake")
    assert strong.occurred_at == datetime.fromtimestamp(1797570000, tz=UTC)
    assert strong.severity.level.value == "severe"  # PAGER orange
    assert strong.severity.score is None  # magnitude is never turned into a score
    assert strong.severity.native_value == Decimal("6.10")
    assert strong.severity.native_unit == "mww"
    assert strong.location is not None
    assert (strong.location.lat, strong.location.lon) == (0.5, -30.25)
    assert strong.location.elevation_m == Decimal("-10000.00")
    assert strong.evidence[0].uri == "https://example.org/fixture/usgs/fx0001"
    assert strong.attributes["tsunami_flag"] is True

    record = result.records[0]
    assert str(record.source_url) == "https://example.org/fixture/usgs/fx0001"
    assert record.published_at == datetime.fromtimestamp(1797570000, tz=UTC)
    assert record.source_updated_at == datetime.fromtimestamp(1797571200, tz=UTC)
    assert record.payload == FEED["features"][0]  # stored as published

    weak = events["fx0002"]
    assert weak is not None
    assert weak.severity.level.value == "unknown"  # no PAGER alert: no severity invented


async def test_feed_setting_selects_the_documented_feed(
    harness: ConnectorHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_USGS_EARTHQUAKES_FEED", "4.5_week")
    await collect(harness, FEED)
    assert str(harness.requests[0].url).endswith("/summary/4.5_week.geojson")


async def test_empty_feed_produces_nothing(harness: ConnectorHarness) -> None:
    empty = copy.deepcopy(FEED)
    empty["features"] = []
    empty["metadata"]["count"] = 0
    result = await collect(harness, empty)
    assert (result.records, result.normalized, result.rejected) == ([], [], [])


async def test_count_mismatch_is_an_invalid_response(harness: ConnectorHarness) -> None:
    body = copy.deepcopy(FEED)
    body["metadata"]["count"] = 99
    with pytest.raises(InvalidResponseError, match="count"):
        await collect(harness, body)


async def test_wrong_document_type_is_an_invalid_response(harness: ConnectorHarness) -> None:
    with pytest.raises(InvalidResponseError):
        await collect(harness, {"type": "Feature", "features": []})


async def test_a_malformed_feature_is_rejected_alone(harness: ConnectorHarness) -> None:
    body = copy.deepcopy(FEED)
    body["features"][1]["properties"]["time"] = "yesterday"
    body["features"][0]["geometry"]["coordinates"] = [-30.25, 95.0, 10.0]
    result = await collect(harness, body)
    assert sorted(r.record.external_id for r in result.rejected) == ["fx0001", "fx0002"]
    assert len(result.normalized) == 2


async def test_unknown_feed_setting_is_a_configuration_error(
    harness: ConnectorHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_USGS_EARTHQUAKES_FEED", "everything_forever")
    with pytest.raises(ValueError, match="feed"):
        harness.build(UsgsEarthquakesProvider, serve(FEED))
