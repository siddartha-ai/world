"""Headlines of, and videos embedded in, source articles, from an excerpt of a recorded
GDELT Global Knowledge Graph file (fixtures/gdelt-events)."""

import re

import httpx2
import pytest

from tests.unit.connectors.conftest import ConnectorHarness, fixture_bytes
from tests.unit.connectors.test_gdelt_events import EXPORT, LATEST, serve, zipped
from worldnexus.modules.events.connectors.gdelt_events import (
    BUCKET_PREFIX,
    COLUMNS,
    LASTUPDATE_URL,
    PUBLISHER_FIELD,
    TITLE_FIELD,
    VIDEOS_FIELD,
    GdeltEventsProvider,
)
from worldnexus.modules.sources import FetchWindow

pytestmark = pytest.mark.anyio

GKG = "20261218073000.gkg.csv.zip"
EXCERPT = fixture_bytes("gdelt-events", "20261218073000.gkg.excerpt.csv").decode()
HOTAIR = "https://hotair.com/ed-morrissey/2026/12/17/thursdays-final-word-n3822006"


def gkg(text: str) -> bytes:
    return zipped(GKG.removesuffix(".zip"), text)


async def test_events_link_the_videos_embedded_in_their_article(harness: ConnectorHarness) -> None:
    provider = harness.build(GdeltEventsProvider, serve({LATEST: EXPORT, GKG: gkg(EXCERPT)}))
    async with provider:
        result = await provider.collect(FetchWindow())

    assert [str(r.url) for r in harness.requests] == [
        LASTUPDATE_URL,
        BUCKET_PREFIX + LATEST,
        BUCKET_PREFIX + GKG,
    ]
    assert result.rejected == []
    assert len(result.normalized) == 30
    linked = {}
    for item in result.normalized:
        assert isinstance(item.record.payload, dict)
        videos = item.item.attributes.get("article_videos")
        assert (VIDEOS_FIELD in item.record.payload) == (videos is not None)
        assert set(item.record.payload) - {VIDEOS_FIELD, TITLE_FIELD, PUBLISHER_FIELD} == set(
            COLUMNS
        )
        # A linked video is not evidence: that stays the article alone.
        assert len(item.item.evidence) <= 1
        if videos is not None:
            linked[str(item.record.source_url)] = videos
    assert linked[HOTAIR] == [
        "https://www.youtube.com/watch?v=FiPqUjLMuA8",
        "https://www.youtube.com/watch?v=w5fLGWrHouk",
        "https://www.youtube.com/watch?v=dxnrGr4gohg",
    ]


async def test_events_carry_their_articles_headline_and_publisher(
    harness: ConnectorHarness,
) -> None:
    provider = harness.build(GdeltEventsProvider, serve({LATEST: EXPORT, GKG: gkg(EXCERPT)}))
    async with provider:
        result = await provider.collect(FetchWindow())
    by_url = {str(i.record.source_url): i.item for i in result.normalized}
    nepal = by_url[
        "https://asianews.network/nepal-presses-israel-for-answers-over-peacekeepers-deaths/"
    ]
    # The entity GDELT wrote (&#x2013;) is shown as the character it stands for.
    headline = "Nepal presses Israel for answers over peacekeepers' deaths \u2013 Asia News Network"
    assert nepal.attributes["article_headline"] == headline
    assert nepal.attributes["article_publisher"] == "asianews.network"
    assert nepal.evidence[0].title == headline
    assert nepal.evidence[0].publisher == "asianews.network"
    assert nepal.description is not None
    assert f"headlined “{headline}” (asianews.network)" in nepal.description
    assert "CAMEO" not in nepal.description


async def test_a_one_word_page_title_is_not_a_headline(harness: ConnectorHarness) -> None:
    # Constructed from the recorded rows: some sites title every page with their name.
    text = re.sub("<PAGE_TITLE>.*?</PAGE_TITLE>", "<PAGE_TITLE>Deadline</PAGE_TITLE>", EXCERPT)
    provider = harness.build(GdeltEventsProvider, serve({LATEST: EXPORT, GKG: gkg(text)}))
    async with provider:
        result = await provider.collect(FetchWindow())
    assert len(result.normalized) == 30
    assert all("article_headline" not in item.item.attributes for item in result.normalized)


async def test_site_wide_players_are_not_linked(harness: ConnectorHarness) -> None:
    # In the recording, five articles of one network carry the same videos on every page.
    rows = [line.split("\t") for line in EXCERPT.splitlines()]
    assert sum("embed/6FeRtbntgBo" in row[21] for row in rows) == 5
    # Give the event's own article that player too (constructed from the recorded rows).
    for row in rows:
        if row[4] == HOTAIR:
            row[21] += ";https://youtube.com/embed/6FeRtbntgBo;"
    text = "\n".join("\t".join(row) for row in rows)
    provider = harness.build(GdeltEventsProvider, serve({LATEST: EXPORT, GKG: gkg(text)}))
    async with provider:
        records = await provider.fetch(FetchWindow())
    payloads = [r.payload for r in records if isinstance(r.payload, dict)]
    videos = [p[VIDEOS_FIELD] for p in payloads if p["SOURCEURL"] == HOTAIR]
    assert videos
    assert all("FiPqUjLMuA8" in v and "6FeRtbntgBo" not in v for v in videos)


@pytest.mark.parametrize(
    "content",
    [
        None,  # 404
        b"not a zip",
        gkg("too\tfew\tcolumns\n"),
        gkg(EXCERPT)[:-200] + b"\0" * 200,
    ],
)
async def test_a_missing_or_broken_video_file_never_costs_an_event(
    harness: ConnectorHarness, content: bytes | None
) -> None:
    files = {LATEST: EXPORT} | ({GKG: content} if content is not None else {})
    provider = harness.build(GdeltEventsProvider, serve(files))
    async with provider:
        result = await provider.collect(FetchWindow())
    assert len(result.normalized) == 30
    assert all("article_videos" not in item.item.attributes for item in result.normalized)
    assert all("article_headline" not in item.item.attributes for item in result.normalized)


async def test_a_server_error_on_the_video_file_never_costs_an_event(
    harness: ConnectorHarness,
) -> None:
    base = serve({LATEST: EXPORT})

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(503) if str(request.url).endswith(GKG) else base(request)

    provider = harness.build(GdeltEventsProvider, handler)
    async with provider:
        result = await provider.collect(FetchWindow())
    assert len(result.normalized) == 30


async def test_headlines_and_videos_can_be_turned_off_separately(
    harness: ConnectorHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    for off, absent, present in (
        ("HEADLINES", "article_headline", "article_videos"),
        ("VIDEO_LINKS", "article_videos", "article_headline"),
    ):
        with monkeypatch.context() as patch:
            patch.setenv(f"PROVIDER_GDELT_EVENTS_{off}", "false")
            provider = harness.build(
                GdeltEventsProvider, serve({LATEST: EXPORT, GKG: gkg(EXCERPT)})
            )
            async with provider:
                result = await provider.collect(FetchWindow())
        seen = {key for item in result.normalized for key in item.item.attributes}
        assert absent not in seen
        assert present in seen


async def test_the_article_file_is_not_read_when_both_are_off(
    harness: ConnectorHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_GDELT_EVENTS_VIDEO_LINKS", "false")
    monkeypatch.setenv("PROVIDER_GDELT_EVENTS_HEADLINES", "false")
    provider = harness.build(GdeltEventsProvider, serve({LATEST: EXPORT, GKG: gkg(EXCERPT)}))
    async with provider:
        await provider.collect(FetchWindow())
    assert [str(r.url) for r in harness.requests] == [LASTUPDATE_URL, BUCKET_PREFIX + LATEST]
