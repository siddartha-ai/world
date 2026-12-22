"""GDELT 2.0 events connector, against responses recorded from GDELT (fixtures/gdelt-events)."""

import hashlib
import io
import zipfile
from datetime import UTC, datetime, timedelta

import httpx2
import pytest

from tests.unit.connectors.conftest import ConnectorHarness, Handler, fixture_bytes
from worldnexus.modules.events.connectors.gdelt_events import (
    BUCKET_PREFIX,
    COLUMNS,
    LASTUPDATE_URL,
    GdeltEventsProvider,
    cameo_match,
)
from worldnexus.modules.sources import FetchWindow, InvalidResponseError

pytestmark = pytest.mark.anyio

SLUG = "gdelt-events"
LATEST = "20261218073000.export.CSV.zip"
GKG = "20261218073000.gkg.csv.zip"  # not served here: see test_gdelt_videos.py
LASTUPDATE = fixture_bytes(SLUG, "lastupdate.txt")
EXPORT = fixture_bytes(SLUG, LATEST)


def serve(files: dict[str, bytes]) -> Handler:
    def handler(request: httpx2.Request) -> httpx2.Response:
        url = str(request.url)
        if url == LASTUPDATE_URL:
            return httpx2.Response(200, content=files.get("lastupdate.txt", LASTUPDATE))
        name = url.removeprefix(BUCKET_PREFIX)
        if name in files:
            return httpx2.Response(200, content=files[name])
        return httpx2.Response(404)

    return handler


def zipped(name: str, text: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(name, text)
    return buffer.getvalue()


def lastupdate_for(content: bytes) -> bytes:
    """A lastupdate.txt listing ``content`` as the latest export (for files built in tests)."""
    digest = hashlib.md5(content, usedforsecurity=False).hexdigest()
    return f"{len(content)} {digest} http://data.gdeltproject.org/gdeltv2/{LATEST}\n".encode()


async def test_recorded_export_is_parsed_filtered_and_normalized(harness: ConnectorHarness) -> None:
    provider = harness.build(GdeltEventsProvider, serve({LATEST: EXPORT}))
    async with provider:
        result = await provider.collect(FetchWindow())

    # 778 rows in the file; only mapped CAMEO codes located at city/region level are kept.
    assert len(result.records) == 30
    assert result.rejected == []
    assert len(result.normalized) == 30
    assert [str(r.url) for r in harness.requests] == [
        LASTUPDATE_URL,
        BUCKET_PREFIX + LATEST,
        BUCKET_PREFIX + GKG,
    ]
    for item in result.normalized:
        record, event = item.record, item.item
        assert isinstance(record.payload, dict)
        assert set(record.payload) == set(COLUMNS)  # the row as published, every column
        assert record.external_id == record.payload["GLOBALEVENTID"]
        assert event.category.value == "geopolitics"
        assert cameo_match(record.payload["EventCode"]) is not None
        assert event.location is not None
        assert event.location.precision.value in {"city", "region"}
        assert event.occurred_at.tzinfo is not None
        assert event.occurred_at.utcoffset() == timedelta(0)
        assert event.source_records[0].role.value == "origin"
        if record.source_url is not None:  # the article's URL is preserved
            assert str(record.source_url) == record.payload["SOURCEURL"]
            assert event.evidence[0].uri == record.payload["SOURCEURL"]
        assert record.published_at == datetime.strptime(
            record.payload["DATEADDED"], "%Y%m%d%H%M%S"
        ).replace(tzinfo=UTC)


async def test_md5_mismatch_with_lastupdate_fails_the_fetch(harness: ConnectorHarness) -> None:
    tampered = EXPORT[:-1] + bytes([EXPORT[-1] ^ 0xFF])
    provider = harness.build(GdeltEventsProvider, serve({LATEST: tampered}))
    async with provider:
        with pytest.raises(InvalidResponseError, match="MD5"):
            await provider.collect(FetchWindow())


async def test_catch_up_fetches_missed_files_and_skips_missing_ones(
    harness: ConnectorHarness,
) -> None:
    earlier = "20261218071500.export.CSV.zip"
    empty = zipped(earlier.removesuffix(".zip"), "")
    # 07:00 is missing (404): GDELT sometimes skips an interval; it is skipped, not fatal.
    provider = harness.build(GdeltEventsProvider, serve({LATEST: EXPORT, earlier: empty}))
    window = FetchWindow(start=datetime(2026, 12, 18, 6, 50, tzinfo=UTC))
    async with provider:
        result = await provider.collect(window)

    fetched = [str(r.url).removeprefix(BUCKET_PREFIX) for r in harness.requests[1:]]
    assert fetched == ["20261218070000.export.CSV.zip", earlier, LATEST, GKG]
    assert len(result.records) == 30
    assert result.covered == window


async def test_catch_up_is_capped(
    harness: ConnectorHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_GDELT_EVENTS_MAX_FILES_PER_RUN", "2")
    provider = harness.build(GdeltEventsProvider, serve({LATEST: EXPORT}))
    async with provider:
        result = await provider.collect(FetchWindow(start=datetime(2026, 12, 17, tzinfo=UTC)))
    # lastupdate.txt, the 2 newest files and the video file of the one that has records
    assert len(harness.requests) == 4
    # Only the files read count as covered; the rest of the gap stays a gap.
    assert result.covered.start == datetime(2026, 12, 18, 7, 0, tzinfo=UTC)


async def test_empty_export_produces_no_records(harness: ConnectorHarness) -> None:
    name = LATEST.removesuffix(".zip")
    empty = zipped(name, "")
    provider = harness.build(
        GdeltEventsProvider, serve({LATEST: empty, "lastupdate.txt": lastupdate_for(empty)})
    )
    async with provider:
        result = await provider.collect(FetchWindow())
    assert result.records == []
    assert result.normalized == []


async def test_a_row_with_the_wrong_column_count_fails_the_fetch(
    harness: ConnectorHarness,
) -> None:
    name = LATEST.removesuffix(".zip")
    broken = zipped(name, "\t".join(["1"] * 60) + "\n")
    provider = harness.build(
        GdeltEventsProvider, serve({LATEST: broken, "lastupdate.txt": lastupdate_for(broken)})
    )
    async with provider:
        with pytest.raises(InvalidResponseError, match="61"):
            await provider.collect(FetchWindow())


async def test_lastupdate_without_an_export_line_fails(harness: ConnectorHarness) -> None:
    provider = harness.build(GdeltEventsProvider, serve({"lastupdate.txt": b"nothing here\n"}))
    async with provider:
        with pytest.raises(InvalidResponseError, match="no export"):
            await provider.collect(FetchWindow())


async def test_bad_row_values_quarantine_only_that_record(harness: ConnectorHarness) -> None:
    provider = harness.build(GdeltEventsProvider, serve({LATEST: EXPORT}))
    async with provider:
        records = await provider.fetch(FetchWindow())
    good = records[0]
    assert isinstance(good.payload, dict)
    bad = good.model_copy(update={"payload": {**good.payload, "ActionGeo_Lat": "123.0"}})
    with pytest.raises(ValueError, match="ActionGeo_Lat"):
        provider.normalize(bad)
    assert provider.normalize(good).title


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("141", ("civil-unrest", "Protest")),
        ("1631", ("sanctions", "Embargo, boycott or sanctions")),
        ("160", None),
        ("190", ("armed-conflict", "Fight")),
        ("183", (None, "Assault")),
        ("040", None),
    ],
)
def test_cameo_mapping(code: str, expected: tuple[str | None, str] | None) -> None:
    assert cameo_match(code) == expected
