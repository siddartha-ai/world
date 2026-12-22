"""GDELT Translingual (ADR-0039), against files recorded from GDELT (fixtures/gdelt-events)."""

import httpx2
import pytest

from tests.unit.connectors.conftest import ConnectorHarness, Handler, fixture_bytes
from tests.unit.connectors.test_gdelt_events import EXPORT, GKG, LATEST, serve
from worldnexus.modules.events.connectors.gdelt_events import (
    BUCKET_PREFIX,
    COLUMNS,
    LASTUPDATE_URL,
    TRANSLATION_LASTUPDATE_URL,
    GdeltEventsProvider,
    source_language,
)
from worldnexus.modules.sources import FetchWindow

pytestmark = pytest.mark.anyio

SLUG = "gdelt-events"
T_EXPORT = "20261221070000.translation.export.CSV.zip"
T_MENTIONS = "20261221070000.translation.mentions.CSV.zip"
FILES = {
    LATEST: EXPORT,
    "lastupdate-translation.txt": fixture_bytes(SLUG, "lastupdate-translation.txt"),
    T_EXPORT: fixture_bytes(SLUG, T_EXPORT),
    T_MENTIONS: fixture_bytes(SLUG, T_MENTIONS),
}


@pytest.mark.parametrize(
    ("info", "expected"),
    [
        ("srclc:spa;eng:GT-SPA 1.0", ("es", "GT-SPA 1.0")),
        ("srclc:kor;eng:GT-KOR 1.0", ("ko", "GT-KOR 1.0")),
        ("srclc:fil;eng:GT-FIL 1.0", ("fil", "GT-FIL 1.0")),  # no two-letter code
        ("", None),
        ("srclc:xx;eng:GT", None),
        ("srclc:qqq;eng:GT-QQQ 1.0", None),  # not an ISO 639-3 code
        ("srclc:spa;eng:<script>", None),
    ],
)
def test_source_language_reads_gdelt_translation_info(
    info: str, expected: tuple[str, str] | None
) -> None:
    assert source_language(info) == expected


def handler_with_translation() -> Handler:
    base = serve(FILES)

    def handler(request: httpx2.Request) -> httpx2.Response:
        if str(request.url) == TRANSLATION_LASTUPDATE_URL:
            return httpx2.Response(200, content=FILES["lastupdate-translation.txt"])
        return base(request)

    return handler


async def test_translingual_is_off_by_default(harness: ConnectorHarness) -> None:
    provider = harness.build(GdeltEventsProvider, serve(FILES))
    async with provider:
        result = await provider.collect(FetchWindow())
    assert [str(r.url) for r in harness.requests] == [
        LASTUPDATE_URL,
        BUCKET_PREFIX + LATEST,
        BUCKET_PREFIX + GKG,
    ]
    assert all(item.item.attributes.get("source_language") is None for item in result.normalized)


async def test_translingual_records_keep_the_source_language(
    harness: ConnectorHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_GDELT_EVENTS_TRANSLINGUAL", "true")
    provider = harness.build(GdeltEventsProvider, handler_with_translation())
    async with provider:
        result = await provider.collect(FetchWindow())

    assert [str(r.url) for r in harness.requests] == [
        LASTUPDATE_URL,
        BUCKET_PREFIX + LATEST,
        TRANSLATION_LASTUPDATE_URL,
        BUCKET_PREFIX + T_EXPORT,
        BUCKET_PREFIX + T_MENTIONS,
        BUCKET_PREFIX + GKG,
    ]
    assert result.rejected == []
    payloads = [(i, i.record.payload) for i in result.normalized]
    assert all(isinstance(p, dict) for _, p in payloads)
    translated = [
        i for i, p in payloads if isinstance(p, dict) and p.get("MentionDocTranslationInfo")
    ]
    english = [
        i for i, p in payloads if isinstance(p, dict) and "MentionDocTranslationInfo" not in p
    ]
    assert english and translated
    languages = set()
    for item in translated:
        record, event = item.record, item.item
        assert isinstance(record.payload, dict)
        # The published row is kept whole, plus the mention's translation info.
        assert set(record.payload) == {*COLUMNS, "MentionDocTranslationInfo"}
        parsed = source_language(record.payload["MentionDocTranslationInfo"])
        assert parsed is not None
        tag, engine = parsed
        assert event.attributes["source_language"] == tag
        assert event.attributes["source_translation"] == f"GDELT {engine}"
        assert "machine-translated" in (event.description or "")
        assert "the article itself is not translated here" in (event.description or "")
        if record.source_url is not None:  # the evidence points at the original article
            assert event.evidence[0].uri == str(record.source_url)
        languages.add(tag)
    assert len(languages) >= 3
    assert "en" not in languages
