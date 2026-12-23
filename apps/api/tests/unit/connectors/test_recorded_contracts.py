"""Replays every response recorded by ``tests/live --record-fixtures`` (ADR-0010).

Each ``tests/fixtures/<slug>/recorded/<time>/capture.json`` lists the real
responses one live run received. The provider is run again against exactly
those bytes, with the settings it had, and must parse every record without
rejecting any. Nothing to replay means nothing is collected here.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest

from tests.unit.connectors.conftest import FIXTURES, ConnectorHarness
from worldnexus.modules.sources import FetchWindow, get_provider_registry

pytestmark = pytest.mark.anyio

CAPTURES = sorted(FIXTURES.glob("*/recorded/*/capture.json"))


@pytest.mark.parametrize("capture", CAPTURES, ids=lambda p: f"{p.parts[-4]}/{p.parts[-2]}")
async def test_recorded_responses_still_parse(
    capture: Path, harness: ConnectorHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    note: dict[str, Any] = json.loads(capture.read_text())
    for key, value in note["env"].items():
        monkeypatch.setenv(key, value)
    by_url = {
        response["url"]: (response, (capture.parent / response["file"]).read_bytes())
        for response in note["responses"]
    }

    def replay(request: httpx2.Request) -> httpx2.Response:
        if str(request.url).endswith(".gkg.csv.zip") and str(request.url) not in by_url:
            return httpx2.Response(404)  # optional GDELT video file, too large to record
        response, body = by_url[str(request.url)]
        headers = {"content-type": response["content_type"]} if response["content_type"] else {}
        return httpx2.Response(response["status"], headers=headers, content=body)

    harness.now = datetime.fromisoformat(note["captured_at"])
    provider = harness.build(get_provider_registry().get(note["provider"]), replay)
    async with provider:
        result = await provider.collect(FetchWindow())
    assert result.rejected == []
    assert len(result.normalized) == len(result.records)
