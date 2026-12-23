"""The CISA KEV connector against recorded catalog entries."""

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest

from tests.unit.connectors.conftest import ConnectorHarness, fixture_json
from worldnexus.modules.events.connectors.cisa_kev import CATALOG_URL, CisaKevProvider
from worldnexus.modules.sources import FetchWindow, ProviderError

pytestmark = pytest.mark.anyio

RECORDED: dict[str, Any] = fixture_json("cisa-kev", "kev.excerpt.json")
CAPTURED_AT = datetime(2026, 12, 23, 18, 30, tzinfo=UTC)


def _serve(body: dict[str, Any]) -> Any:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert str(request.url) == CATALOG_URL
        return httpx2.Response(200, json=body)

    return handler


def _whole() -> dict[str, Any]:
    return {**RECORDED, "count": len(RECORDED["vulnerabilities"])}


async def test_entries_become_vulnerability_events(harness: ConnectorHarness) -> None:
    harness.now = CAPTURED_AT
    async with harness.build(CisaKevProvider, _serve(_whole())) as provider:
        result = await provider.collect(FetchWindow())
    assert result.rejected == []
    # CVE-2021-44228 was added in 2021, before the default 365 days.
    assert len(result.normalized) == len(RECORDED["vulnerabilities"]) - 1
    # The catalog goes back years; a first run still claims only a day of coverage.
    assert result.covered.start == CAPTURED_AT - timedelta(days=1)

    by_cve = {n.item.attributes["cve_id"]: n.item for n in result.normalized}
    event = by_cve["CVE-2026-145459"]
    assert event.title.startswith("CVE-2026-145459: Apple")
    assert (event.category, event.subcategory) == ("cybersecurity", "vulnerability")
    assert event.occurred_at == datetime(2026, 12, 22, tzinfo=UTC)  # the day CISA listed it
    assert event.severity.level == "unknown"  # the catalog gives none, so none is claimed
    assert event.location is None
    assert str(event.evidence[0].uri) == "https://nvd.nist.gov/vuln/detail/CVE-2026-145459"


async def test_ransomware_use_is_stated_only_when_cisa_knows(harness: ConnectorHarness) -> None:
    harness.now = CAPTURED_AT
    async with harness.build(CisaKevProvider, _serve(_whole())) as provider:
        result = await provider.collect(FetchWindow())
    known = {
        e["cveID"]
        for e in RECORDED["vulnerabilities"]
        if e["knownRansomwareCampaignUse"] == "Known"
    }
    for normalized in result.normalized:
        event = normalized.item
        said = "ransomware campaigns" in (event.description or "")
        assert said == (event.attributes["cve_id"] in known)


async def test_older_entries_are_kept_when_asked_for(
    harness: ConnectorHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_CISA_KEV_MAX_AGE_DAYS", "3650")
    harness.now = CAPTURED_AT
    async with harness.build(CisaKevProvider, _serve(_whole())) as provider:
        result = await provider.collect(FetchWindow())
    assert "CVE-2021-44228" in {r.external_id for r in result.records}


async def test_a_truncated_catalog_is_refused(harness: ConnectorHarness) -> None:
    # The excerpt as recorded: the catalog's own count, 1863, and 14 entries.
    harness.now = CAPTURED_AT
    async with harness.build(CisaKevProvider, _serve(RECORDED)) as provider:
        with pytest.raises(ProviderError, match="count is 1863 but it lists 14"):
            await provider.collect(FetchWindow())
