"""The events read API against real PostGIS: filters, pagination, points, detail.

Every row is a labelled fixture (factories.py); nothing here is real data.
"""

from datetime import UTC, datetime, timedelta

import httpx2
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.integration.db.factories import make_event, make_record, make_source
from worldnexus.modules.events.models import (
    Event,
    EventCategory,
    EventCluster,
    EventClusterMember,
    EventEnrichment,
    SeverityLevel,
)
from worldnexus.modules.events.repository import CategoryRepository
from worldnexus.modules.geo.repository import CountryRepository

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

T0 = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)


async def _category(session: AsyncSession, slug: str) -> EventCategory:
    category = await CategoryRepository(session).get_by_slug(slug)
    assert category is not None
    return category


async def _seed(session: AsyncSession) -> dict[str, Event]:
    """Three fixture events from two fixture sources."""
    quakes = await make_source(session, slug="fixture-quakes", name="Fixture quakes")
    news = await make_source(session, slug="fixture-news", name="Fixture news")
    disaster = await _category(session, "natural-disaster")
    earthquake = await _category(session, "earthquake")
    politics = await _category(session, "geopolitics")
    india = await CountryRepository(session).get_by_iso_code("IN")
    assert india is not None

    quake = await make_event(
        session,
        category=disaster,
        subcategory_id=earthquake.id,
        title="Fixture M5.1 earthquake",
        description="fixture: strong shaking reported",
        occurred_at=T0,
        lat=28.6,
        lon=77.2,
        record=await make_record(session, quakes),
        severity_level=SeverityLevel.MODERATE,
        country_id=india.id,
    )
    protest = await make_event(
        session,
        category=politics,
        title="Fixture protest in a capital",
        occurred_at=T0 + timedelta(hours=1),
        lat=35.7,
        lon=139.7,
        record=await make_record(session, news),
    )
    unplaced = await make_event(
        session,
        category=politics,
        title="Fixture statement without a place",
        occurred_at=T0 + timedelta(hours=2),
        record=await make_record(session, news),
    )
    return {"quake": quake, "protest": protest, "unplaced": unplaced}


def _ids(body: dict[str, object]) -> list[str]:
    data = body["data"]
    assert isinstance(data, dict)
    return [item["id"] for item in data["items"]]


async def test_lists_newest_first_with_source_attribution(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    events = await _seed(session)
    response = await db_api_client.get("/api/v1/events", params={"start": T0.isoformat()})

    assert response.status_code == 200
    body = response.json()
    assert _ids(body) == [str(events[k].id) for k in ("unplaced", "protest", "quake")]
    quake = body["data"]["items"][2]
    assert quake["category"] == {"slug": "natural-disaster", "name": "Natural disasters"}
    assert quake["subcategory"]["slug"] == "earthquake"
    assert quake["location"] == {"lat": 28.6, "lon": 77.2, "precision": "exact", "place_name": None}
    assert quake["country"] == {"code": "IN", "name": "India", "method": "source"}
    assert quake["source"]["slug"] == "fixture-quakes"
    assert quake["source"]["attribution"].startswith("fixture")


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"q": "EARTHQUAKE"}, ["quake"]),
        ({"q": "shaking"}, ["quake"]),
        ({"q": "100%"}, []),
        ({"category": "geopolitics"}, ["unplaced", "protest"]),
        ({"category": "earthquake"}, ["quake"]),
        ({"country": "in"}, ["quake"]),
        ({"severity": "moderate"}, ["quake"]),
        ({"source": "fixture-news"}, ["unplaced", "protest"]),
        (
            {"source": ["fixture-news", "fixture-quakes"], "sort": "oldest"},
            ["quake", "protest", "unplaced"],
        ),
        ({"end": (T0 + timedelta(minutes=30)).isoformat()}, ["quake"]),
        ({"bbox": "60,0,100,40"}, ["quake"]),
        ({"bbox": "130,30,-170,40"}, ["protest"]),  # crosses the antimeridian
    ],
)
async def test_filters(
    session: AsyncSession,
    db_api_client: httpx2.AsyncClient,
    params: dict[str, str | list[str]],
    expected: list[str],
) -> None:
    events = await _seed(session)
    response = await db_api_client.get("/api/v1/events", params={"start": T0.isoformat(), **params})
    assert response.status_code == 200, response.text
    assert _ids(response.json()) == [str(events[k].id) for k in expected]


async def test_first_seen_after_lists_what_is_new_whenever_it_occurred(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    events = await _seed(session)
    looked = T0 + timedelta(days=1)
    for event in events.values():
        event.first_seen_at = looked - timedelta(hours=1)
    events["quake"].first_seen_at = looked + timedelta(minutes=1)  # occurred at T0, stored later
    await session.flush()

    params = {"first_seen_after": looked.isoformat()}
    response = await db_api_client.get("/api/v1/events", params=params)
    assert _ids(response.json()) == [str(events["quake"].id)]


async def test_country_filter_matches_enrichment_countries(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    events = await _seed(session)
    session.add(
        EventEnrichment(
            event_id=events["protest"].id,
            version="fixture",
            normalized_title="fixture",
            title_tokens=[],
            title_key="0" * 64,
            fingerprint="0" * 64,
            country_codes=["JP"],
            primary_country_code="JP",
            primary_country_method="place_name",
            location_status="valid",
            usable_for_proximity=True,
            day_precision=False,
            organizations=[],
            persons=[],
            named_locations=[],
            identifiers=[],
            details={},
            enriched_at=T0,
        )
    )
    await session.flush()

    response = await db_api_client.get("/api/v1/events", params={"country": "JP"})
    items = response.json()["data"]["items"]
    assert [i["id"] for i in items] == [str(events["protest"].id)]
    assert items[0]["country"] == {"code": "JP", "name": "Japan", "method": "place_name"}


async def test_cursor_pagination_walks_every_event_once(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    events = await _seed(session)
    seen: list[str] = []
    cursor: str | None = None
    for _ in range(5):
        params = {"start": T0.isoformat(), "limit": "1"}
        if cursor:
            params["cursor"] = cursor
        page = (await db_api_client.get("/api/v1/events", params=params)).json()["data"]
        seen += [i["id"] for i in page["items"]]
        cursor = page["page"]["next_cursor"]
        if cursor is None:
            break
    assert seen == [str(events[k].id) for k in ("unplaced", "protest", "quake")]


async def test_rejects_bad_input(db_api_client: httpx2.AsyncClient) -> None:
    assert (await db_api_client.get("/api/v1/events", params={"cursor": "nope"})).json()[
        "code"
    ] == "invalid_cursor"
    assert (await db_api_client.get("/api/v1/events", params={"category": "x"})).json()[
        "code"
    ] == "unknown_category"
    bad_bbox = await db_api_client.get("/api/v1/events", params={"bbox": "1,2,3"})
    assert bad_bbox.status_code == 422
    assert bad_bbox.json()["code"] == "invalid_filter"
    swapped = await db_api_client.get(
        "/api/v1/events", params={"start": T0.isoformat(), "end": T0.isoformat()}
    )
    assert swapped.status_code == 422
    naive = await db_api_client.get("/api/v1/events", params={"start": "2026-01-01T00:00:00"})
    assert naive.status_code == 422


async def test_points_are_geojson_with_lon_lat_order(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    events = await _seed(session)
    response = await db_api_client.get(
        "/api/v1/events/points", params={"start": T0.isoformat(), "limit": "1"}
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["type"] == "FeatureCollection"
    assert data["total"] == 2  # the unplaced event has no point
    assert data["truncated"] is True
    [feature] = data["features"]
    assert feature["id"] == str(events["protest"].id)
    assert feature["geometry"] == {"type": "Point", "coordinates": [139.7, 35.7]}
    assert feature["properties"]["category"] == "geopolitics"
    assert [s["slug"] for s in data["sources"]] == ["fixture-news"]


async def test_detail_includes_locations_and_source_records(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    events = await _seed(session)
    response = await db_api_client.get(f"/api/v1/events/{events['quake'].id}")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["description"] == "fixture: strong shaking reported"
    assert data["locations"][0]["is_primary"] is True
    [record] = data["source_records"]
    assert record["role"] == "origin"
    assert record["source"]["slug"] == "fixture-quakes"


async def test_unknown_event_is_a_404_problem(db_api_client: httpx2.AsyncClient) -> None:
    response = await db_api_client.get("/api/v1/events/00000000-0000-7000-8000-000000000000")
    assert response.status_code == 404
    assert response.json()["code"] == "event_not_found"


async def test_categories_list_the_taxonomy(db_api_client: httpx2.AsyncClient) -> None:
    data = (await db_api_client.get("/api/v1/events/categories")).json()["data"]
    slugs = {c["slug"] for c in data}
    assert "natural-disaster" in slugs
    disaster = next(c for c in data if c["slug"] == "natural-disaster")
    assert "earthquake" in {s["slug"] for s in disaster["subcategories"]}


async def test_stats_count_the_window(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    events = await _seed(session)
    session.add(
        EventEnrichment(
            event_id=events["quake"].id,
            version="fixture",
            normalized_title="fixture",
            title_tokens=[],
            title_key="0" * 64,
            fingerprint="0" * 64,
            country_codes=["IN"],
            primary_country_code="IN",
            primary_country_method="source",
            location_status="valid",
            usable_for_proximity=True,
            day_precision=False,
            organizations=[],
            persons=[],
            named_locations=[],
            identifiers=[],
            details={},
            enriched_at=T0,
        )
    )
    await session.flush()
    window = {"start": T0.isoformat(), "end": (T0 + timedelta(hours=3)).isoformat()}
    response = await db_api_client.get("/api/v1/events/stats", params=window)

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["events_detected"] == 3
    assert data["earthquakes"] == 1
    assert data["countries_represented"] == 1
    assert data["by_category"] == [
        {"slug": "geopolitics", "name": "Geopolitics", "count": 2},
        {"slug": "natural-disaster", "name": "Natural disasters", "count": 1},
    ]
    assert [(s["source"]["slug"], s["count"]) for s in data["by_source"]] == [
        ("fixture-news", 2),
        ("fixture-quakes", 1),
    ]
    timeline = data["timeline"]
    assert timeline["bucket_seconds"] == 300
    assert len(timeline["buckets"]) == 36
    assert sum(b["count"] for b in timeline["buckets"]) == 3
    assert timeline["buckets"][0] == {"start": "2026-03-01T12:00:00Z", "count": 1}


async def test_stats_respect_filters(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    await _seed(session)
    params = {
        "start": T0.isoformat(),
        "end": (T0 + timedelta(hours=3)).isoformat(),
        "source": "fixture-news",
    }
    data = (await db_api_client.get("/api/v1/events/stats", params=params)).json()["data"]
    assert data["events_detected"] == 2
    assert data["earthquakes"] == 0
    assert [c["slug"] for c in data["by_category"]] == ["geopolitics"]


async def test_stats_count_weather_alerts_that_have_not_ended(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    weather = await _category(session, "weather")
    now = datetime.now(UTC)
    await make_event(  # running now
        session,
        category=weather,
        title="Fixture storm warning",
        occurred_at=now - timedelta(days=3),
        occurred_until=now + timedelta(hours=6),
    )
    await make_event(  # forecast for tomorrow
        session, category=weather, title="Fixture forecast", occurred_at=now + timedelta(days=1)
    )
    await make_event(  # over
        session,
        category=weather,
        title="Fixture past storm",
        occurred_at=now - timedelta(days=2),
        occurred_until=now - timedelta(days=1),
    )
    await make_event(  # retracted
        session,
        category=weather,
        title="Fixture retracted warning",
        occurred_at=now + timedelta(hours=1),
        status="retracted",
    )
    data = (await db_api_client.get("/api/v1/events/stats")).json()["data"]
    assert data["active_weather_alerts"] == 2
    assert data["events_detected"] == 0  # none occurred in the last 24 hours


async def test_stats_with_nothing_stored_are_zero(db_api_client: httpx2.AsyncClient) -> None:
    response = await db_api_client.get("/api/v1/events/stats", params={"start": T0.isoformat()})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["events_detected"] == 0
    assert data["by_source"] == []
    assert all(b["count"] == 0 for b in data["timeline"]["buckets"])


async def test_related_lists_other_reports_in_the_cluster(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    events = await _seed(session)
    politics = await _category(session, "geopolitics")
    cluster = EventCluster(
        category_id=politics.id,
        representative_event_id=events["protest"].id,
        report_count=2,
        first_occurred_at=T0,
        first_seen_at=T0,
        last_seen_at=T0,
    )
    session.add(cluster)
    await session.flush()
    for key in ("protest", "unplaced"):
        session.add(EventClusterMember(cluster_id=cluster.id, event_id=events[key].id))
    await session.flush()

    response = await db_api_client.get(f"/api/v1/events/{events['protest'].id}/related")
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["cluster_id"] == str(cluster.id)
    assert data["report_count"] == 2
    assert [i["id"] for i in data["items"]] == [str(events["unplaced"].id)]
    assert data["items"][0]["source"]["slug"] == "fixture-news"


async def test_related_is_empty_for_an_ungrouped_event(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    events = await _seed(session)
    data = (await db_api_client.get(f"/api/v1/events/{events['quake'].id}/related")).json()["data"]
    assert data == {"cluster_id": None, "report_count": 1, "items": []}


async def test_related_for_an_unknown_event_is_a_404(db_api_client: httpx2.AsyncClient) -> None:
    response = await db_api_client.get(
        "/api/v1/events/0190a000-0000-7000-8000-000000000000/related"
    )
    assert response.status_code == 404
    assert response.json()["code"] == "event_not_found"


async def test_sources_lists_only_sources_with_events(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    await _seed(session)
    await make_source(session, slug="fixture-silent", name="Fixture silent")
    response = await db_api_client.get("/api/v1/events/sources")
    assert response.status_code == 200
    assert [s["slug"] for s in response.json()["data"]] == ["fixture-news", "fixture-quakes"]
