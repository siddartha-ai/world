"""The events read API against real PostGIS: filters, pagination, points, detail.

Every row is a labelled fixture (factories.py); nothing here is real data.
"""

from datetime import UTC, datetime, timedelta

import httpx2
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.integration.db.factories import make_event, make_record, make_source
from worldnexus.modules.events.models import Event, EventCategory, EventEnrichment, SeverityLevel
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
