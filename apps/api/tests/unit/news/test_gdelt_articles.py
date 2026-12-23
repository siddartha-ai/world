"""The headline connector against a recorded Global Knowledge Graph excerpt."""

from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

import httpx2
import pytest

from tests.unit.connectors.conftest import NOW, ConnectorHarness, recorded_headlines
from tests.unit.connectors.conftest import harness as harness  # the fixture
from worldnexus.modules.news.connectors.gdelt_articles import (
    GdeltArticlesProvider,
    mentioned_countries,
)
from worldnexus.modules.news.topics import Topic
from worldnexus.modules.sources import FetchWindow, ProviderError

pytestmark = pytest.mark.anyio

STAMP = datetime(2026, 12, 18, 7, 30, tzinfo=UTC)


async def _collect(harness: ConnectorHarness, now: datetime = NOW, start: datetime | None = None):  # type: ignore[no-untyped-def]
    harness.now = now
    async with harness.build(GdeltArticlesProvider, recorded_headlines) as provider:
        return await provider.collect(FetchWindow(start=start))


async def test_keeps_only_headlines_of_a_topic(harness: ConnectorHarness) -> None:
    result = await _collect(harness, start=STAMP - timedelta(minutes=15))
    assert result.rejected == []
    drafts = [n.item for n in result.normalized]
    assert len(drafts) == 32  # 37 recorded rows, 5 of them on no topic
    assert {m.topic for d in drafts for m in d.topics} == set(Topic)
    assert all(d.seen_at == STAMP for d in drafts)

    [nigeria] = [d for d in drafts if d.outlet == "rockymounttelegram.com"]
    assert nigeria.title == (
        "Nigeria faces widespread electricity outage after national power grid failure"
    )
    assert nigeria.url.startswith("http://www.rockymounttelegram.com/")
    assert "NG" in nigeria.countries
    assert [m.topic for m in nigeria.topics] == [Topic.INFRASTRUCTURE]


async def test_stores_no_article_text_and_no_people(harness: ConnectorHarness) -> None:
    result = await _collect(harness, start=STAMP - timedelta(minutes=15))
    payload = result.records[0].payload
    assert isinstance(payload, dict)
    assert set(payload) == {"title", "outlet", "themes", "countries", "seen_at", "published_at"}


async def test_a_file_published_early_is_not_dated_in_the_future(
    harness: ConnectorHarness,
) -> None:
    early = STAMP - timedelta(minutes=4)
    drafts = [n.item for n in (await _collect(harness, now=early)).normalized]
    assert drafts
    assert all(d.seen_at == early for d in drafts)
    assert all(d.published_at is None or d.published_at <= early for d in drafts)


async def test_catches_up_on_missed_files_and_skips_missing_ones(harness: ConnectorHarness) -> None:
    result = await _collect(harness)  # a first run: up to four files, three answer 404
    assert len(result.normalized) == 32
    files = [r.url.path.rsplit("/", 1)[1] for r in harness.requests][1:]
    assert files == [
        "20261218064500.gkg.csv.zip",
        "20261218070000.gkg.csv.zip",
        "20261218071500.gkg.csv.zip",
        "20261218073000.gkg.csv.zip",
    ]


@pytest.mark.parametrize(
    ("newest_stored", "files"),
    [
        (STAMP - timedelta(minutes=15), 1),  # the file before this one was read
        (STAMP - timedelta(minutes=24), 1),  # ... nine minutes before its nominal time
        (STAMP - timedelta(minutes=30), 2),
        (STAMP - timedelta(minutes=39), 2),
        (STAMP - timedelta(days=2), 4),  # the most one run may read
    ],
)
async def test_downloads_only_files_not_read_yet(
    harness: ConnectorHarness, newest_stored: datetime, files: int
) -> None:
    await _collect(harness, start=newest_stored)
    assert len(harness.requests) == 1 + files  # lastupdate.txt first


def _damaged(change: Callable[[bytes], bytes]) -> Callable[[httpx2.Request], httpx2.Response]:
    def handler(request: httpx2.Request) -> httpx2.Response:
        response = recorded_headlines(request)
        if request.url.path.endswith(".zip") and response.status_code == 200:
            return httpx2.Response(200, content=change(response.content))
        return response

    return handler


@pytest.fixture(params=["checksum", "listing"])
def broken(request: pytest.FixtureRequest) -> Iterator[Callable[[httpx2.Request], httpx2.Response]]:
    if request.param == "checksum":
        yield _damaged(lambda content: content[:-1] + b"\x01")
    else:
        yield lambda _: httpx2.Response(200, content=b"<html>maintenance</html>")


async def test_refuses_files_that_fail_their_checks(
    harness: ConnectorHarness, broken: Callable[[httpx2.Request], httpx2.Response]
) -> None:
    async with harness.build(GdeltArticlesProvider, broken) as provider:
        with pytest.raises(ProviderError):
            await provider.collect(FetchWindow())


def test_countries_come_from_place_names_not_fips_codes() -> None:
    # In FIPS 10-4, which GDELT uses, AU is Austria; in ISO it is Australia.
    locations = (
        "1#Austria#AU#AU##47.3333#13.3333#AU#10;1#Nigeria#NI#NI##10#8#NI#20;1#Austria#AU#AU#####30"
    )
    assert mentioned_countries(locations) == ["AT", "NG"]
    assert mentioned_countries("") == []
