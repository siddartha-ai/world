"""Headlines end to end: the recorded file is ingested, then read through the API."""

import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest
from alembic import command
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from tests.integration.db.conftest import ScratchDatabases, alembic_config
from tests.integration.db.factories import make_source
from tests.unit.connectors.conftest import recorded_headlines
from worldnexus.core.redis import create_redis_client
from worldnexus.core.settings import Settings
from worldnexus.db.engine import UTC_SESSION_OPTIONS
from worldnexus.modules.news import NewsReport, ingest_news, news_provider
from worldnexus.modules.news.models import Article
from worldnexus.modules.news.schemas import title_key
from worldnexus.modules.sources import ingestion_coverage

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

SLUG = "gdelt-articles"
STAMP = datetime(2026, 12, 18, 7, 30, tzinfo=UTC)


@pytest.fixture(scope="module")
def news_database_url() -> Iterator[str]:
    databases = ScratchDatabases(Settings())
    url = databases.create()
    command.upgrade(alembic_config(url), "head")
    yield url
    databases.drop_all()


@pytest.fixture
async def sessions(news_database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(news_database_url, connect_args={"options": UTC_SESSION_OPTIONS})
    yield async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.execute(
            text("TRUNCATE news_article, sources_ingestion_run, sources_source CASCADE")
        )
    await engine.dispose()


@pytest.fixture
async def redis() -> AsyncIterator[Redis]:
    client = create_redis_client(Settings())

    async def clear() -> None:
        if keys := [key async for key in client.scan_iter(match=f"*{SLUG}*")]:
            await client.delete(*keys)

    await clear()
    yield client
    await clear()
    await client.aclose()


async def _ingest(
    sessions: async_sessionmaker[AsyncSession], redis: Redis, now: datetime = STAMP
) -> NewsReport:
    return await ingest_news(
        news_provider(SLUG),
        settings=Settings(),
        session_factory=sessions,
        redis=redis,
        transport=httpx2.MockTransport(recorded_headlines),
        now=lambda: now,
    )


async def test_ingests_once_and_drops_headlines_past_retention(
    sessions: async_sessionmaker[AsyncSession], redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert (await _ingest(sessions, redis)).status == "skipped"  # disabled by default
    monkeypatch.setenv("PROVIDER_GDELT_ARTICLES_ENABLED", "true")

    first = await _ingest(sessions, redis)
    assert (first.status, first.articles_created) == ("succeeded", 32)
    again = await _ingest(sessions, redis, STAMP + timedelta(minutes=5))
    assert (again.articles_created, again.articles_unchanged) == (0, 32)

    later = await _ingest(sessions, redis, STAMP + timedelta(days=31))
    assert later.articles_deleted == 32
    async with sessions() as session:
        assert await session.scalar(text("SELECT count(*) FROM news_article")) == 0


async def test_reading_headlines_does_not_count_as_event_coverage(
    sessions: async_sessionmaker[AsyncSession], redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_GDELT_ARTICLES_ENABLED", "true")
    await _ingest(sessions, redis)
    async with sessions() as session:
        coverage = await ingestion_coverage(
            session, start=STAMP - timedelta(days=1), end=STAMP + timedelta(days=1)
        )
    assert SLUG not in {c.slug for c in coverage}


# --- The API, on fixture rows ---------------------------------------------------------


async def _article(session: AsyncSession, source_id: uuid.UUID, n: int, **values: Any) -> Article:
    title = values.pop("title", f"Fixture headline number {n} about ports")
    article = Article(
        source_id=source_id,
        external_id=f"fixture-{n}",
        url=f"https://news.example/{n}",
        url_hash=f"{n:064x}",
        title=title,
        title_key=title_key(title),
        outlet=values.pop("outlet", "news.example"),
        seen_at=values.pop("seen_at", STAMP - timedelta(minutes=n)),
        published_at=values.pop("published_at", None),
        topics=values.pop("topics", ["maritime"]),
        matches=values.pop(
            "matches", [{"topic": "maritime", "theme": "MARITIME_INCIDENT", "word": "ports"}]
        ),
        country_codes=values.pop("country_codes", ["IN"]),
    )
    assert not values
    session.add(article)
    await session.flush()
    return article


async def _seed(session: AsyncSession) -> None:
    source = await make_source(session, slug=SLUG, name="Fixture headlines")
    await _article(session, source.id, 1)
    await _article(session, source.id, 2, title="Fixture copy printed by many papers")
    await _article(
        session,
        source.id,
        3,
        title="Fixture Copy Printed by Many Papers | Other",
        outlet="other.example",
    )
    await _article(session, source.id, 4, country_codes=["JP", "IN"], title="100% fixture_tariff")
    await _article(
        session,
        source.id,
        5,
        topics=["cyber"],
        matches=[{"topic": "cyber", "theme": "CYBER_ATTACK", "word": "hack"}],
        title="Fixture hack of a harbour office",
    )


async def test_lists_a_syndicated_headline_once(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    await _seed(session)
    response = await db_api_client.get("/api/v1/headlines", params={"topic": "maritime"})
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert [(i["title"], i["article_count"]) for i in data["items"]] == [
        ("Fixture headline number 1 about ports", 1),
        # The copy that was read first stands for all of them.
        ("Fixture Copy Printed by Many Papers | Other", 2),
        ("100% fixture_tariff", 1),
    ]
    assert data["items"][0]["countries"] == [{"code": "IN", "name": "India"}]
    assert data["items"][0]["topics"][0]["word"] == "ports"
    assert [s["slug"] for s in data["sources"]] == [SLUG]


async def test_pages_through_headlines_without_repeats(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    await _seed(session)
    seen: list[str] = []
    cursor: str | None = None
    for _ in range(10):
        params = {"limit": "1", **({"cursor": cursor} if cursor else {})}
        data = (await db_api_client.get("/api/v1/headlines", params=params)).json()["data"]
        seen += [i["title"] for i in data["items"]]
        cursor = data["page"]["next_cursor"]
        if cursor is None:
            break
    assert len(seen) == len(set(seen)) == 4


@pytest.mark.parametrize(
    ("params", "count"),
    [
        ({"country": "jp"}, 1),
        ({"q": "HARBOUR"}, 1),
        ({"q": "0% f"}, 1),  # % and _ are ordinary characters
        ({"q": "fixture_copy"}, 0),
        ({"start": (STAMP - timedelta(minutes=2)).isoformat()}, 2),
        ({"end": (STAMP - timedelta(minutes=4)).isoformat()}, 1),
    ],
)
async def test_filters(
    session: AsyncSession, db_api_client: httpx2.AsyncClient, params: dict[str, str], count: int
) -> None:
    await _seed(session)
    data = (await db_api_client.get("/api/v1/headlines", params=params)).json()["data"]
    assert len(data["items"]) == count


async def test_counts_headlines_outlets_and_countries(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    await _seed(session)
    params = {
        "topic": "maritime",
        "start": (STAMP - timedelta(hours=6)).isoformat(),
        "end": STAMP.isoformat(),
    }
    data = (await db_api_client.get("/api/v1/headlines/stats", params=params)).json()["data"]
    assert (data["stories"], data["articles"], data["outlets"]) == (3, 4, 2)
    assert [(c["code"], c["stories"]) for c in data["countries"]] == [("IN", 3), ("JP", 1)]
    assert sum(b["stories"] for b in data["buckets"]) == 3
    assert data["buckets"][0]["stories"] == 0  # quiet periods are listed too


@pytest.mark.parametrize(
    "params",
    [
        {"topic": "sport"},
        {"country": "IND"},
        {"q": "x"},
        {"cursor": "not-a-cursor"},
        {"limit": "1000"},
        {"start": "2026-12-18T07:00:00Z", "end": "2026-12-17T07:00:00Z"},
    ],
)
async def test_rejects_bad_parameters(
    db_api_client: httpx2.AsyncClient, params: dict[str, str]
) -> None:
    response = await db_api_client.get("/api/v1/headlines", params=params)
    assert response.status_code in (400, 422), response.text
