"""The National Weather Service connector against recorded alerts."""

import copy
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest

from tests.unit.connectors.conftest import ConnectorHarness, fixture_json
from worldnexus.modules.events.connectors.nws_alerts import ACTIVE_URL, NwsAlertsProvider
from worldnexus.modules.events.schemas import CanonicalEvent
from worldnexus.modules.sources import FetchWindow, ProviderResult

pytestmark = pytest.mark.anyio

RECORDED: dict[str, Any] = fixture_json("nws-alerts", "active.excerpt.json")
EXPIRED: dict[str, Any] = fixture_json("nws-alerts", "expired.excerpt.json")
CAPTURED_AT = datetime(2026, 12, 23, 22, 58, tzinfo=UTC)


async def _collect(
    harness: ConnectorHarness, body: dict[str, Any] = RECORDED
) -> ProviderResult[CanonicalEvent | None]:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert str(request.url).startswith(f"{ACTIVE_URL}?")
        return httpx2.Response(200, json=body)

    harness.now = CAPTURED_AT
    async with harness.build(NwsAlertsProvider, handler) as provider:
        return await provider.collect(FetchWindow())


def _events(result: ProviderResult[CanonicalEvent | None]) -> dict[str, CanonicalEvent]:
    return {n.record.external_id: n.item for n in result.normalized if n.item is not None}


async def test_one_watch_from_several_offices_is_one_event(harness: ConnectorHarness) -> None:
    result = await _collect(harness)
    assert result.rejected == []
    assert result.covered.start == CAPTURED_AT - timedelta(minutes=5)
    events = _events(result)
    assert len(RECORDED["features"]) == 7
    assert len(events) == 5  # three offices issued tornado watch 742

    watch = events["US.TO.A.0742.2026"]
    assert watch.title.startswith("Tornado Watch: ")
    assert (watch.category, watch.subcategory) == ("weather", "tornado")
    assert watch.severity.level == "extreme"  # as CAP rates it
    assert watch.occurred_until == datetime(2026, 12, 24, 2, tzinfo=UTC)
    assert watch.country_code == "US"
    assert watch.location is None  # these alerts name counties and carry no shape


async def test_a_polygon_gives_the_middle_of_the_area(harness: ConnectorHarness) -> None:
    storm = _events(await _collect(harness))["KJAX.SV.W.0279.2026"]
    assert (storm.category, storm.subcategory) == ("weather", "severe-thunderstorm")
    assert storm.location is not None
    assert storm.location.precision == "region"
    feature = next(
        f for f in RECORDED["features"] if ".SV.W." in f["properties"]["parameters"]["VTEC"][0]
    )
    lons, lats = zip(*feature["geometry"]["coordinates"][0], strict=True)
    assert min(lats) < storm.location.lat < max(lats)
    assert min(lons) < storm.location.lon < max(lons)


async def test_marine_alerts_have_no_country(harness: ConnectorHarness) -> None:
    marine = _events(await _collect(harness))["KILM.MA.W.0104.2026"]
    assert marine.title == (
        "Special Marine Warning: Coastal waters from Cape Fear NC to Little River Inlet SC out "
        "20 NM; Coastal waters from Little River Inlet to Murrells Inlet SC out 20 NM"
    )
    assert (marine.category, marine.subcategory) == ("weather", None)
    assert marine.country_code is None


async def test_a_warning_until_further_notice_has_no_end(harness: ConnectorHarness) -> None:
    flood = _events(await _collect(harness))["KCAE.FL.W.0008.2026"]
    assert flood.occurred_at == datetime(2026, 12, 25, 4, 30, tzinfo=UTC)  # begins later
    assert flood.occurred_until is None
    assert flood.status == "active"


async def test_an_expired_alert_is_resolved(harness: ConnectorHarness) -> None:
    (event,) = _events(await _collect(harness, EXPIRED)).values()
    assert event.status == "resolved"
    assert event.occurred_until == datetime(2026, 12, 23, 21, 11, tzinfo=UTC)


async def test_an_alert_replaced_before_it_begins_is_no_event(harness: ConnectorHarness) -> None:
    # The recorded flood warning with only its action changed to "upgraded".
    body = copy.deepcopy(RECORDED)
    body["features"] = [f for f in body["features"] if "KCAE" in str(f["properties"]["parameters"])]
    parameters = body["features"][0]["properties"]["parameters"]
    parameters["VTEC"] = [parameters["VTEC"][0].replace(".CON.", ".UPG.")]
    result = await _collect(harness, body)
    assert [n.item for n in result.normalized] == [None]


async def test_only_extreme_alerts_unless_asked(
    harness: ConnectorHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _collect(harness)
    monkeypatch.setenv("PROVIDER_NWS_ALERTS_INCLUDE_SEVERE", "true")
    await _collect(harness)
    assert [r.url.params["severity"] for r in harness.requests] == ["Extreme", "Extreme,Severe"]
