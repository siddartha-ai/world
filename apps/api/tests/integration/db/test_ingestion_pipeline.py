"""The ingestion pipeline end to end: real PostGIS and Redis, mocked provider HTTP.

Provider responses are the recorded GDELT files and the labelled SYNTHETIC
USGS and Open-Meteo fixtures (tests/fixtures/<slug>/README.md). No live service
is called. Each test commits to its own throwaway database, emptied afterwards.
"""

import copy
import json
from collections.abc import AsyncIterator, Callable, Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx2
import pytest
from alembic import command
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from tests.integration.db.conftest import ScratchDatabases, alembic_config
from tests.unit.connectors.conftest import fixture_bytes, fixture_json
from worldnexus.core.redis import create_redis_client
from worldnexus.core.settings import Settings
from worldnexus.db.engine import UTC_SESSION_OPTIONS
from worldnexus.modules.events import IngestionReport, ingest_provider
from worldnexus.modules.events.connectors.gdelt_events import (
    BUCKET_PREFIX,
    LASTUPDATE_URL,
    GdeltEventsProvider,
)
from worldnexus.modules.events.connectors.open_meteo import OpenMeteoProvider
from worldnexus.modules.events.connectors.usgs_earthquakes import UsgsEarthquakesProvider
from worldnexus.modules.events.ingestion import LOCK_PREFIX, EventProvider

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

SLUGS = ("usgs-earthquakes", "gdelt-events", "open-meteo")
USGS_FEED: dict[str, Any] = fixture_json("usgs-earthquakes", "synthetic-feed.json")
OPEN_METEO: list[dict[str, Any]] = fixture_json("open-meteo", "synthetic-forecast.json")
GDELT_LATEST = "20261218073000.export.CSV.zip"
T0 = datetime(2026, 12, 18, 7, 30, tzinfo=UTC)

Handler = Callable[[httpx2.Request], httpx2.Response]


@pytest.fixture(scope="module")
def pipeline_database_url() -> Iterator[str]:
    databases = ScratchDatabases(Settings())
    url = databases.create()
    command.upgrade(alembic_config(url), "head")
    yield url
    databases.drop_all()


@pytest.fixture
async def engine(pipeline_database_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(
        pipeline_database_url, connect_args={"options": UTC_SESSION_OPTIONS}
    )
    yield engine
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "TRUNCATE events_event_source, events_event_evidence, events_event_location,"
                " events_event_entity, events_entity, events_event, sources_source_record,"
                " sources_ingestion_run, sources_source CASCADE"
            )
        )
    await engine.dispose()


@pytest.fixture
def sessions(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
async def redis() -> AsyncIterator[Redis]:
    client = create_redis_client(Settings())

    async def clear() -> None:
        for slug in SLUGS:
            keys = [key async for key in client.scan_iter(match=f"*{slug}*")]
            if keys:
                await client.delete(*keys)

    await clear()
    yield client
    await clear()
    await client.aclose()


@pytest.fixture(autouse=True)
def enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    for slug in SLUGS:
        monkeypatch.setenv(f"PROVIDER_{slug.upper().replace('-', '_')}_ENABLED", "true")
    monkeypatch.setenv(
        "PROVIDER_OPEN_METEO_LOCATIONS", "FIXTURE Atlantic|0.5|-25.0;FIXTURE Pacific|-40.0|-120.0"
    )


class Pipeline:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], redis: Redis) -> None:
        self.sessions = sessions
        self.redis = redis
        self.settings = Settings()
        self.now = T0
        self.requests: list[httpx2.Request] = []

    async def run(self, provider: EventProvider, handler: Handler) -> IngestionReport:
        def recording(request: httpx2.Request) -> httpx2.Response:
            self.requests.append(request)
            return handler(request)

        report = await ingest_provider(
            provider,
            settings=self.settings,
            session_factory=self.sessions,
            redis=self.redis,
            transport=httpx2.MockTransport(recording),
            now=lambda: self.now,
        )
        self.now += timedelta(minutes=5)
        return report

    async def rows(self, sql: str, **params: object) -> list[Any]:
        async with self.sessions() as session:
            return list((await session.execute(text(sql), params)).all())


@pytest.fixture
def pipeline(sessions: async_sessionmaker[AsyncSession], redis: Redis) -> Pipeline:
    return Pipeline(sessions, redis)


def json_response(body: object, status: int = 200) -> Handler:
    return lambda request: httpx2.Response(status, json=body)


def gdelt_files(request: httpx2.Request) -> httpx2.Response:
    url = str(request.url)
    if url == LASTUPDATE_URL:
        return httpx2.Response(200, content=fixture_bytes("gdelt-events", "lastupdate.txt"))
    if url == BUCKET_PREFIX + GDELT_LATEST:
        return httpx2.Response(200, content=fixture_bytes("gdelt-events", GDELT_LATEST))
    return httpx2.Response(404)


# --- storing, linking, de-duplicating ---------------------------------------------


async def test_first_run_stores_records_and_links_events(pipeline: Pipeline) -> None:
    report = await pipeline.run(UsgsEarthquakesProvider, json_response(USGS_FEED))

    assert report.status == "succeeded"
    assert (report.records_fetched, report.records_created) == (4, 4)
    assert (report.events_created, report.records_quarantined) == (2, 0)

    records = await pipeline.rows(
        "SELECT external_id, status, source_url, payload FROM sources_source_record"
        " ORDER BY external_id"
    )
    assert [(r[0], r[1]) for r in records] == [
        ("fx0001", "valid"),
        ("fx0002", "valid"),
        ("fx0003", "valid"),  # quarry blast: kept as data, no event
        ("fx0004", "valid"),  # deleted at the source: kept as data, no event
    ]
    assert records[0][2] == "https://example.org/fixture/usgs/fx0001"  # original URL kept
    assert records[0][3] == USGS_FEED["features"][0]  # payload verbatim

    links = await pipeline.rows(
        "SELECT r.external_id, s.role, e.title FROM events_event_source s"
        " JOIN sources_source_record r ON r.id = s.source_record_id"
        " JOIN events_event e ON e.id = s.event_id ORDER BY r.external_id"
    )
    assert links == [
        ("fx0001", "origin", "FIXTURE M 6.1 - ocean test point"),
        ("fx0002", "origin", "FIXTURE M 2.7 - ocean test point"),
    ]

    times = await pipeline.rows(
        "SELECT occurred_at, first_seen_at, last_updated_at FROM events_event ORDER BY occurred_at"
    )
    assert times[0][0] == datetime.fromtimestamp(1797570000, tz=UTC)
    assert all(t.utcoffset() == timedelta(0) for row in times for t in row)
    assert times[0][1] == T0

    run = await pipeline.rows(
        "SELECT status, records_fetched, records_created, stats, window_start, window_end"
        " FROM sources_ingestion_run"
    )
    assert run[0][0:3] == ("succeeded", 4, 4)
    assert run[0][3]["events_created"] == 2
    assert run[0][3]["duration_ms"] >= 0
    assert run[0][3]["duration_ms"] >= 0
    assert run[0][4] is None and run[0][5] == T0

    source = await pipeline.rows(
        "SELECT slug, kind, is_enabled, allowed_hosts, poll_interval_seconds FROM sources_source"
    )
    assert source == [("usgs-earthquakes", "feed", True, ["earthquake.usgs.gov"], 300)]


async def test_rerunning_the_same_data_changes_nothing(pipeline: Pipeline) -> None:
    await pipeline.run(UsgsEarthquakesProvider, json_response(USGS_FEED))
    report = await pipeline.run(UsgsEarthquakesProvider, json_response(USGS_FEED))

    assert report.status == "succeeded"
    assert (report.records_unchanged, report.records_created, report.records_updated) == (4, 0, 0)
    assert report.events_created == report.events_updated == 0
    assert await pipeline.rows("SELECT count(*) FROM sources_source_record") == [(4,)]
    assert await pipeline.rows("SELECT count(*) FROM events_event") == [(2,)]
    windows = await pipeline.rows(
        "SELECT window_start, window_end FROM sources_ingestion_run ORDER BY started_at"
    )
    assert windows[1][0] == windows[0][1]  # each run continues where the last ended


async def test_updates_revise_events_and_deletions_retract_them(pipeline: Pipeline) -> None:
    await pipeline.run(UsgsEarthquakesProvider, json_response(USGS_FEED))
    revised = copy.deepcopy(USGS_FEED)
    revised["features"][0]["properties"].update(
        mag=6.3, updated=1797579000000, title="FIXTURE M 6.3 - ocean test point"
    )
    revised["features"][1]["properties"]["status"] = "deleted"

    report = await pipeline.run(UsgsEarthquakesProvider, json_response(revised))

    assert (report.records_updated, report.records_unchanged) == (2, 2)
    assert (report.events_updated, report.events_retracted, report.events_created) == (1, 1, 0)
    events = await pipeline.rows(
        "SELECT title, status, severity_native, first_seen_at, last_updated_at"
        " FROM events_event ORDER BY occurred_at"
    )
    assert events[0][0:3] == ("FIXTURE M 6.3 - ocean test point", "active", Decimal("6.3"))
    assert events[0][3] == T0  # first seen never moves
    assert events[0][4] > T0
    assert events[1][1] == "retracted"
    links = await pipeline.rows("SELECT count(*) FROM events_event_source")
    assert links == [(2,)]  # still one origin link per event, no duplicates


async def test_empty_response_creates_no_events(pipeline: Pipeline) -> None:
    empty = copy.deepcopy(USGS_FEED)
    empty["features"], empty["metadata"]["count"] = [], 0

    report = await pipeline.run(UsgsEarthquakesProvider, json_response(empty))

    assert report.status == "succeeded"
    assert report.records_fetched == 0
    assert await pipeline.rows("SELECT count(*) FROM events_event") == [(0,)]
    assert await pipeline.rows("SELECT count(*) FROM sources_source_record") == [(0,)]


async def test_invalid_records_are_quarantined_and_the_rest_ingested(pipeline: Pipeline) -> None:
    body = copy.deepcopy(USGS_FEED)
    body["features"][1]["properties"]["time"] = "yesterday"

    report = await pipeline.run(UsgsEarthquakesProvider, json_response(body))

    assert report.status == "partial"
    assert (report.records_quarantined, report.events_created) == (1, 1)
    quarantined = await pipeline.rows(
        "SELECT external_id, validation_errors FROM sources_source_record"
        " WHERE status = 'quarantined'"
    )
    assert quarantined[0][0] == "fx0002"
    assert quarantined[0][1][0]["field"] == "properties.time"
    assert await pipeline.rows("SELECT status FROM sources_ingestion_run") == [("partial",)]


# --- failures and limits ----------------------------------------------------------


async def test_a_failing_provider_fails_only_its_own_run(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_USGS_EARTHQUAKES_MAX_RETRIES", "0")
    failed = await pipeline.run(UsgsEarthquakesProvider, json_response({}, status=503))
    succeeded = await pipeline.run(GdeltEventsProvider, gdelt_files)

    assert failed.status == "failed"
    assert failed.reason == "http_error: provider answered HTTP 503"
    assert succeeded.status == "succeeded"
    runs = await pipeline.rows(
        "SELECT s.slug, r.status, r.error_message FROM sources_ingestion_run r"
        " JOIN sources_source s ON s.id = r.source_id ORDER BY r.started_at"
    )
    assert runs == [
        ("usgs-earthquakes", "failed", "http_error: provider answered HTTP 503"),
        ("gdelt-events", "succeeded", None),
    ]
    # A failed run does not move the window: the next run starts from the last success.
    retry = await pipeline.run(UsgsEarthquakesProvider, json_response(USGS_FEED))
    assert retry.window_start is None


async def test_spent_request_budget_fails_the_run_without_calling_the_provider(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_USGS_EARTHQUAKES_RATE_LIMITS", "1/3600")
    pipeline.settings = Settings(providers_rate_limit_max_wait_seconds=0)
    await pipeline.run(UsgsEarthquakesProvider, json_response(USGS_FEED))
    calls = len(pipeline.requests)

    report = await pipeline.run(UsgsEarthquakesProvider, json_response(USGS_FEED))

    assert report.status == "failed"
    assert report.reason is not None and report.reason.startswith("rate_limited")
    assert len(pipeline.requests) == calls


async def test_disabled_provider_is_skipped_without_a_run(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_USGS_EARTHQUAKES_ENABLED", "false")
    report = await pipeline.run(UsgsEarthquakesProvider, json_response(USGS_FEED))
    assert report.status == "skipped"
    assert pipeline.requests == []
    assert await pipeline.rows("SELECT count(*) FROM sources_ingestion_run") == [(0,)]


async def test_concurrent_ingestion_of_one_provider_is_skipped(pipeline: Pipeline) -> None:
    lock = pipeline.redis.lock(LOCK_PREFIX + "usgs-earthquakes", timeout=60)
    assert await lock.acquire(blocking=False)
    try:
        report = await pipeline.run(UsgsEarthquakesProvider, json_response(USGS_FEED))
    finally:
        await lock.release()
    assert report.status == "skipped"
    assert report.reason == "another ingestion of it is running"
    assert pipeline.requests == []


# --- the three providers ------------------------------------------------------------


async def test_recorded_gdelt_export_becomes_linked_events(pipeline: Pipeline) -> None:
    report = await pipeline.run(GdeltEventsProvider, gdelt_files)

    assert report.status == "succeeded"
    assert (report.records_created, report.events_created) == (30, 30)
    rows = await pipeline.rows(
        "SELECT r.source_url, r.payload->>'SOURCEURL', ev.uri FROM events_event_source s"
        " JOIN sources_source_record r ON r.id = s.source_record_id"
        " LEFT JOIN events_event_evidence ev ON ev.event_id = s.event_id"
    )
    assert len(rows) == 30
    assert all(url == published == evidence for url, published, evidence in rows)
    located = await pipeline.rows("SELECT count(*) FROM events_event_location")
    assert located == [(30,)]


async def test_forecast_hazards_are_retracted_when_the_forecast_drops_them(
    pipeline: Pipeline,
) -> None:
    first = await pipeline.run(OpenMeteoProvider, json_response(OPEN_METEO))
    assert (first.records_created, first.events_created) == (6, 2)

    calmer = json.loads(json.dumps(OPEN_METEO))
    calmer[0]["daily"]["weather_code"] = [3, 63, 99]  # heavy rain downgraded to moderate
    second = await pipeline.run(OpenMeteoProvider, json_response(calmer))

    assert (second.records_updated, second.events_retracted) == (1, 1)
    statuses = await pipeline.rows("SELECT title, status FROM events_event ORDER BY occurred_at")
    assert statuses == [
        ("Forecast: heavy rain in FIXTURE Atlantic on 2026-12-19", "retracted"),
        ("Forecast: thunderstorm with heavy hail in FIXTURE Atlantic on 2026-12-20", "active"),
    ]
