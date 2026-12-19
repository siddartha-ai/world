"""Historical replay API (ADR-0033): event timeline with ingestion coverage and CSV
export, against real PostGIS. Every row is a labelled fixture."""

import csv
import io
from datetime import UTC, datetime, timedelta

import httpx2
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.integration.db.factories import make_event, make_record, make_source
from worldnexus.modules.events.models import EventCategory
from worldnexus.modules.events.repository import CategoryRepository
from worldnexus.modules.sources.models import IngestionRun, RunStatus, Source

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

T0 = datetime(2026, 3, 1, tzinfo=UTC)


async def _category(session: AsyncSession, slug: str) -> EventCategory:
    category = await CategoryRepository(session).get_by_slug(slug)
    assert category is not None
    return category


async def _run(session: AsyncSession, source: Source, start: datetime, end: datetime) -> None:
    session.add(
        IngestionRun(
            source_id=source.id,
            status=RunStatus.SUCCEEDED,
            window_start=start,
            window_end=end,
            started_at=end,
            finished_at=end + timedelta(minutes=1),
        )
    )
    await session.flush()


async def _seed(session: AsyncSession) -> Source:
    source = await make_source(session, slug="fixture-replay", name="Fixture replay feed")
    disaster = await _category(session, "natural-disaster")
    weather = await _category(session, "weather")
    for hours, category, title in [
        (0.5, disaster, "Fixture quake A"),
        (0.75, weather, "Fixture storm"),
        (2.25, disaster, "=Fixture quake B"),
        (30, disaster, "Fixture quake outside the window"),
    ]:
        record = await make_record(session, source)
        record.published_at = T0 + timedelta(hours=hours + 1)
        await make_event(
            session,
            category=category,
            title=title,
            occurred_at=T0 + timedelta(hours=hours),
            lat=10.0,
            lon=20.0,
            record=record,
        )
    # Polled for 00:00-01:30 only.
    await _run(session, source, T0, T0 + timedelta(minutes=90))
    return source


async def test_timeline_counts_buckets_by_occurrence_with_coverage(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    await _seed(session)
    response = await db_api_client.get(
        "/api/v1/events/timeline",
        params={
            "start": T0.isoformat(),
            "end": (T0 + timedelta(hours=4)).isoformat(),
            "bucket_seconds": 3600,
        },
    )
    assert response.status_code == 200
    body = response.json()["data"]
    assert body["bucket_seconds"] == 3600
    assert body["total"] == 3
    assert body["by_category"] == [
        {"category": "natural-disaster", "events": 2},
        {"category": "weather", "events": 1},
    ]
    buckets = body["buckets"]
    assert [b["total"] for b in buckets] == [2, 0, 1, 0]
    assert buckets[0]["by_category"] == {"natural-disaster": 1, "weather": 1}
    assert [b["coverage"] for b in buckets] == ["covered", "partial", "not_covered", "not_covered"]
    assert buckets[1]["start"].startswith("2026-03-01T01:00")
    assert body["earliest_event_at"].startswith("2026-03-01T00:30")
    assert body["latest_event_at"].startswith("2026-03-02T06:00")
    [coverage] = [s for s in body["sources"] if s["slug"] == "fixture-replay"]
    assert coverage["windows"] == [{"start": "2026-03-01T00:00:00Z", "end": "2026-03-01T01:30:00Z"}]


async def test_timeline_filters_and_picks_a_bucket(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    await _seed(session)
    response = await db_api_client.get(
        "/api/v1/events/timeline",
        params={
            "start": T0.isoformat(),
            "end": (T0 + timedelta(days=3)).isoformat(),
            "category": "weather",
        },
    )
    body = response.json()["data"]
    assert body["bucket_seconds"] == 3600  # 72 buckets <= 240
    assert body["total"] == 1
    assert len(body["buckets"]) == 72


@pytest.mark.parametrize(
    "params",
    [
        {"start": "2026-03-01T00:00:00Z"},
        {"start": "2026-03-01T00:00:00Z", "end": "2026-02-01T00:00:00Z"},
        {"start": "2026-01-01T00:00:00Z", "end": "2026-03-01T00:00:00Z", "bucket_seconds": 3600},
        {"start": "2000-01-01T00:00:00Z", "end": "2026-03-01T00:00:00Z"},
    ],
)
async def test_timeline_rejects_bad_periods(
    db_api_client: httpx2.AsyncClient, params: dict[str, str | int]
) -> None:
    assert (await db_api_client.get("/api/v1/events/timeline", params=params)).status_code == 422


async def test_list_shows_publication_time_apart_from_occurrence(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    await _seed(session)
    response = await db_api_client.get(
        "/api/v1/events", params={"start": T0.isoformat(), "q": "storm"}
    )
    [item] = response.json()["data"]["items"]
    assert item["occurred_at"].startswith("2026-03-01T00:45")
    assert item["published_at"].startswith("2026-03-01T01:45")


async def test_export_streams_filtered_rows_oldest_first(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    await _seed(session)
    response = await db_api_client.get(
        "/api/v1/events/export",
        params={
            "start": T0.isoformat(),
            "end": (T0 + timedelta(hours=4)).isoformat(),
            "category": "natural-disaster",
        },
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["x-total-count"] == "2"
    assert response.headers["x-export-truncated"] == "false"
    assert "attachment" in response.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert [r["title"] for r in rows] == ["Fixture quake A", "'=Fixture quake B"]
    first = rows[0]
    assert first["category"] == "natural-disaster"
    assert first["occurred_at"].startswith("2026-03-01T00:30")
    assert first["published_at"].startswith("2026-03-01T01:30")
    assert first["source"] == "Fixture replay feed"
    assert first["attribution"].startswith("fixture")
    assert (first["lat"], first["lon"]) == ("10.0", "20.0")


async def test_export_with_no_matches_has_only_the_header(
    db_api_client: httpx2.AsyncClient,
) -> None:
    response = await db_api_client.get("/api/v1/events/export", params={"q": "nothing-matches"})
    assert response.status_code == 200
    assert response.text.splitlines()[0].startswith("id,title,category")
    assert len(response.text.splitlines()) == 1
