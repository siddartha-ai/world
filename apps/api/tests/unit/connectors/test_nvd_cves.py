"""The NVD connector against recorded critical CVEs."""

import copy
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx2
import pytest

from tests.unit.connectors.conftest import ConnectorHarness, fixture_json
from worldnexus.modules.events.connectors.nvd_cves import API_URL, NvdCvesProvider
from worldnexus.modules.events.schemas import CanonicalEvent
from worldnexus.modules.sources import FetchWindow, ProviderError, ProviderResult

pytestmark = pytest.mark.anyio

RECORDED: dict[str, Any] = fixture_json("nvd-cves", "critical.excerpt.json")
CAPTURED_AT = datetime(2026, 12, 23, 22, 58, 38, tzinfo=UTC)


def _whole() -> dict[str, Any]:
    whole = copy.deepcopy(RECORDED)
    whole["totalResults"] = len(whole["vulnerabilities"])
    return whole


async def _collect(
    harness: ConnectorHarness, body: dict[str, Any]
) -> ProviderResult[CanonicalEvent | None]:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert str(request.url).startswith(f"{API_URL}?")
        return httpx2.Response(200, json=body)

    harness.now = CAPTURED_AT
    async with harness.build(NvdCvesProvider, handler) as provider:
        return await provider.collect(FetchWindow())


async def test_critical_cves_become_vulnerability_events(harness: ConnectorHarness) -> None:
    result = await _collect(harness, _whole())
    assert result.rejected == []
    assert len(result.normalized) == 5
    # Two weeks are read, one day of coverage is claimed (ADR-0033).
    assert result.covered.start == CAPTURED_AT - timedelta(days=1)
    params = harness.requests[0].url.params
    assert params["cvssV3Severity"] == "CRITICAL"
    assert params["pubStartDate"] == "2026-12-09T22:58:38.000Z"
    assert params["pubEndDate"] == "2026-12-23T22:58:38.000Z"

    event = {n.record.external_id: n.item for n in result.normalized}["CVE-2026-156256"]
    assert event is not None
    assert event.title == (
        "CVE-2026-156256: A vulnerability was detected in Linksys Velop LN1100 "
        "1.0.9.216616/1.0.1.213146/1.0.8.216033"
    )
    assert (event.category, event.subcategory) == ("cybersecurity", "vulnerability")
    assert event.occurred_at == datetime(2026, 12, 21, 15, 38, 1, 850_000, tzinfo=UTC)
    assert (event.severity.native_value, event.severity.native_unit) == (Decimal(10), "CVSS 3.1")
    assert event.location is None
    assert event.attributes["cross_reference_ids"] == ["cve:CVE-2026-156256"]


async def test_the_score_is_not_turned_into_a_severity_level(harness: ConnectorHarness) -> None:
    result = await _collect(harness, _whole())
    assert {n.item.severity.level for n in result.normalized if n.item} == {"unknown"}


async def test_a_rejected_cve_is_no_event(harness: ConnectorHarness) -> None:
    body = _whole()
    body["vulnerabilities"][0]["cve"]["vulnStatus"] = "Rejected"
    result = await _collect(harness, body)
    assert [n.item is None for n in result.normalized] == [True, False, False, False, False]


async def test_an_incomplete_answer_is_refused(harness: ConnectorHarness) -> None:
    # The excerpt as recorded: the API's own total, 36, and 5 entries.
    with pytest.raises(ProviderError, match="totalResults is 36 but the answer lists 5"):
        await _collect(harness, RECORDED)
