"""The GDACS connector against recorded feed items."""

from datetime import UTC, datetime
from typing import Any

import httpx2
import pytest

from tests.unit.connectors.conftest import ConnectorHarness, fixture_bytes
from worldnexus.modules.events.connectors.gdacs_alerts import FEED_URL, GdacsAlertsProvider
from worldnexus.modules.events.schemas import CanonicalEvent
from worldnexus.modules.sources import FetchWindow, ProviderError, ProviderResult

pytestmark = pytest.mark.anyio

RECORDED = fixture_bytes("gdacs-alerts", "rss.excerpt.xml")
CAPTURED_AT = datetime(2026, 12, 23, 22, 58, tzinfo=UTC)


def _serve(body: bytes) -> Any:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert str(request.url) == FEED_URL
        return httpx2.Response(200, content=body)

    return handler


async def _collect(
    harness: ConnectorHarness, body: bytes = RECORDED
) -> ProviderResult[CanonicalEvent | None]:
    harness.now = CAPTURED_AT
    async with harness.build(GdacsAlertsProvider, _serve(body)) as provider:
        return await provider.collect(FetchWindow())


async def test_recorded_items_become_events(harness: ConnectorHarness) -> None:
    result = await _collect(harness)
    assert result.rejected == []
    events = {n.record.external_id: n.item for n in result.normalized}
    assert len(events) == 7

    cyclone = events["TC1001357"]
    assert cyclone is not None
    assert cyclone.title == "Tropical cyclone ZITA-26 in French Polynesia"
    assert (cyclone.category, cyclone.subcategory) == ("weather", "tropical-cyclone")
    assert cyclone.severity.level == "minor"  # GDACS green
    assert (str(cyclone.severity.native_value), cyclone.severity.native_unit) == ("120.37", "km/h")
    assert cyclone.occurred_at == datetime(2026, 12, 22, 6, tzinfo=UTC)
    assert (cyclone.status, cyclone.occurred_until) == ("active", None)
    assert cyclone.country_code == "PF"
    assert cyclone.location is not None
    assert (cyclone.location.lat, cyclone.location.lon) == (-13.6, -149)
    assert cyclone.location.precision == "region"
    assert cyclone.attributes["cross_reference_ids"] == ["gdacs:TC1001357"]


async def test_a_flood_without_a_measurement_claims_none(harness: ConnectorHarness) -> None:
    flood = {n.record.external_id: n.item for n in (await _collect(harness)).normalized}[
        "FL1104329"
    ]
    assert flood is not None
    assert flood.title == "Flood in Democratic Republic of Congo"
    assert flood.severity.native_value is None  # the feed says 'Magnitude 0' without a unit
    assert "21 deaths" in (flood.description or "")
    assert flood.attributes["occurred_at_precision"] == "day"


async def test_only_a_finished_event_is_resolved(harness: ConnectorHarness) -> None:
    events = {n.record.external_id: n.item for n in (await _collect(harness)).normalized}
    burning, burnt_out = events["WF1034721"], events["WF1034610"]
    drought = events["DR1027450"]
    assert burning is not None
    assert burnt_out is not None
    assert drought is not None
    assert burning.status == "active"
    assert burnt_out.status == "resolved"
    assert burnt_out.occurred_until == datetime(2026, 12, 19, tzinfo=UTC)
    # GDACS lists it as not current and titles it "Drought is on going in …".
    assert drought.status == "active"


async def test_several_countries_are_not_reduced_to_the_first(harness: ConnectorHarness) -> None:
    events = {n.record.external_id: n.item for n in (await _collect(harness)).normalized}
    drought = events["DR1027450"]
    assert drought is not None
    assert drought.title == (
        "Drought in Democratic Republic of Congo, Cameroon, Ethiopia and 8 more"
    )
    assert drought.severity.level == "severe"  # GDACS orange
    assert drought.country_code is None
    assert len(drought.attributes["countries"]) == 11


async def test_earthquakes_are_left_to_usgs(harness: ConnectorHarness) -> None:
    events = {n.record.external_id: n.item for n in (await _collect(harness)).normalized}
    assert events["EQ1583745"] is None


async def test_a_bad_item_is_quarantined_alone(harness: ConnectorHarness) -> None:
    body = RECORDED.replace(
        b"<gdacs:alertlevel>Orange</gdacs:alertlevel>",
        b"<gdacs:alertlevel>Purple</gdacs:alertlevel>",
    )
    result = await _collect(harness, body)
    assert [r.record.external_id for r in result.rejected] == ["DR1027450"]
    assert len(result.normalized) == 6


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (b'<!DOCTYPE rss [<!ENTITY a "b">]><rss><channel/></rss>', "document type"),
        (b"<rss><channel>", "not valid XML"),
        (b"<html><body>Maintenance</body></html>", "not RSS"),
        ("<rss><channel/></rss>".encode("utf-16"), "not UTF-8"),
    ],
)
async def test_anything_but_the_feed_is_refused(
    harness: ConnectorHarness, body: bytes, message: str
) -> None:
    with pytest.raises(ProviderError, match=message):
        await _collect(harness, body)
