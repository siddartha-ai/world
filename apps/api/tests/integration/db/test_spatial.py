"""Spatial storage and queries on PostGIS geography points (SRID 4326).

All coordinates are arbitrary fixture inputs, not observations.
"""

from datetime import timedelta

import pytest
from psycopg import errors as pg_errors
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from tests.integration.db.factories import FIXTURE_TIME, make_category, make_event
from worldnexus.modules.events.models import EventStatus, LocationPrecision, LocationRole
from worldnexus.modules.events.repository import BoundingBox, EventFilter, EventRepository

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

# One degree of longitude on the WGS 84 equator, in metres (spheroid distance).
EQUATOR_DEGREE_M = 111_319.49

ALL = EventFilter()


async def test_point_round_trip_keeps_lon_lat_order(session: AsyncSession) -> None:
    event = await make_event(session, lat=48.5, lon=-123.25)
    row = (
        await session.execute(
            text(
                "SELECT ST_X(location::geometry), ST_Y(location::geometry), ST_SRID(location),"
                " GeometryType(location) FROM events_event_location WHERE event_id = :id"
            ),
            {"id": event.id},
        )
    ).one()
    assert tuple(row) == (-123.25, 48.5, 4326, "POINT")


async def test_column_rejects_non_point_geometry(session: AsyncSession) -> None:
    event = await make_event(session)
    with pytest.raises(DBAPIError) as caught:
        async with session.begin_nested():
            await session.execute(
                text(
                    "INSERT INTO events_event_location (event_id, location, precision, role)"
                    " VALUES (:id, 'SRID=4326;LINESTRING(0 0, 1 1)'::geography, 'exact', 'primary')"
                ),
                {"id": event.id},
            )
    assert isinstance(caught.value.orig, pg_errors.Error)
    assert "does not match column type" in str(caught.value.orig)


async def test_out_of_range_coordinates_rejected_before_postgis(session: AsyncSession) -> None:
    """PostGIS would silently wrap these, so the repository refuses them first."""
    event = await make_event(session)
    repository = EventRepository(session)
    for lat, lon in ((91.0, 0.0), (0.0, 180.5), (float("nan"), 0.0)):
        with pytest.raises(ValueError, match="must be between"):
            await repository.add_location(
                event,
                lat=lat,
                lon=lon,
                precision=LocationPrecision.EXACT,
                role=LocationRole.MENTIONED,
            )


async def test_within_radius(session: AsyncSession) -> None:
    category = await make_category(session)
    at_origin = await make_event(session, category=category, lat=0.0, lon=0.0)
    one_degree_east = await make_event(session, category=category, lat=0.0, lon=1.0)
    await make_event(session, category=category, lat=0.0, lon=10.0)
    scoped = EventFilter(category_id=category.id)
    repository = EventRepository(session)

    near = await repository.list_within_radius(lat=0.0, lon=0.0, radius_m=50_000, filters=scoped)
    assert [e.id for e in near] == [at_origin.id]

    wider = await repository.list_within_radius(
        lat=0.0, lon=0.0, radius_m=EQUATOR_DEGREE_M + 10, filters=scoped
    )
    assert {e.id for e in wider} == {at_origin.id, one_degree_east.id}

    with pytest.raises(ValueError, match="radius_m"):
        await repository.list_within_radius(lat=0.0, lon=0.0, radius_m=0, filters=scoped)


async def test_any_location_counts_and_events_are_not_duplicated(session: AsyncSession) -> None:
    category = await make_category(session)
    event = await make_event(session, category=category, lat=0.0, lon=0.0)
    repository = EventRepository(session)
    await repository.add_location(
        event, lat=0.01, lon=0.01, precision=LocationPrecision.CITY, role=LocationRole.AFFECTED
    )
    found = await repository.list_within_radius(
        lat=0.0, lon=0.0, radius_m=10_000, filters=EventFilter(category_id=category.id)
    )
    assert [e.id for e in found] == [event.id]


async def test_bounding_box(session: AsyncSession) -> None:
    category = await make_category(session)
    inside = await make_event(session, category=category, lat=10.0, lon=10.0)
    await make_event(session, category=category, lat=30.0, lon=10.0)
    box = BoundingBox(min_lat=0.0, min_lon=0.0, max_lat=20.0, max_lon=20.0)
    found = await EventRepository(session).list_in_bbox(box, EventFilter(category_id=category.id))
    assert [e.id for e in found] == [inside.id]


async def test_bounding_box_across_antimeridian(session: AsyncSession) -> None:
    category = await make_category(session)
    west_of_line = await make_event(session, category=category, lat=0.0, lon=179.5)
    east_of_line = await make_event(session, category=category, lat=0.0, lon=-179.5)
    await make_event(session, category=category, lat=0.0, lon=0.0)
    box = BoundingBox(min_lat=-5.0, min_lon=179.0, max_lat=5.0, max_lon=-179.0)
    assert box.crosses_antimeridian
    found = await EventRepository(session).list_in_bbox(box, EventFilter(category_id=category.id))
    assert {e.id for e in found} == {west_of_line.id, east_of_line.id}


async def test_bounding_box_validation() -> None:
    with pytest.raises(ValueError, match="min_lat"):
        BoundingBox(min_lat=10.0, min_lon=0.0, max_lat=0.0, max_lon=1.0)
    with pytest.raises(ValueError, match="lat must be between"):
        BoundingBox(min_lat=-91.0, min_lon=0.0, max_lat=0.0, max_lon=1.0)


async def test_nearest_orders_by_distance_with_metres(session: AsyncSession) -> None:
    category = await make_category(session)
    far = await make_event(session, category=category, lat=0.0, lon=2.0)
    near = await make_event(session, category=category, lat=0.0, lon=1.0)
    results = await EventRepository(session).nearest(
        lat=0.0, lon=0.0, filters=EventFilter(category_id=category.id)
    )
    assert [event.id for event, _ in results] == [near.id, far.id]
    assert results[0][1] == pytest.approx(EQUATOR_DEGREE_M, abs=1.0)
    assert results[1][1] == pytest.approx(2 * EQUATOR_DEGREE_M, abs=2.0)


async def test_spatial_queries_combine_with_time_and_status(session: AsyncSession) -> None:
    category = await make_category(session)
    old = await make_event(
        session, category=category, lat=0.0, lon=0.0, occurred_at=FIXTURE_TIME - timedelta(days=10)
    )
    recent = await make_event(session, category=category, lat=0.0, lon=0.0)
    await make_event(session, category=category, lat=0.0, lon=0.0, status=EventStatus.RETRACTED)
    repository = EventRepository(session)
    window = EventFilter(category_id=category.id, start=FIXTURE_TIME - timedelta(days=1))
    found = await repository.list_within_radius(lat=0.0, lon=0.0, radius_m=1_000, filters=window)
    assert [e.id for e in found] == [recent.id]

    everything = EventFilter(category_id=category.id, include_retracted=True)
    found = await repository.list_within_radius(
        lat=0.0, lon=0.0, radius_m=1_000, filters=everything
    )
    assert len(found) == 3
    assert found[-1].id == old.id  # newest first


@pytest.mark.parametrize(
    ("query", "index"),
    [
        (
            "SELECT id FROM events_event_location"
            " WHERE ST_DWithin(location, ST_MakePoint(0, 0)::geography, 1000)",
            "ix_events_event_location_location",
        ),
        (
            "SELECT id FROM events_event_location"
            " WHERE ST_Intersects(geometry(location), ST_MakeEnvelope(0, 0, 1, 1, 4326))",
            "ix_events_event_location_location_geom",
        ),
    ],
)
async def test_spatial_predicates_can_use_gist_indexes(
    session: AsyncSession, query: str, index: str
) -> None:
    # Tables are tiny in tests, so forbid sequential scans to see the index is usable.
    await session.execute(text("SET LOCAL enable_seqscan = off"))
    plan = "\n".join(row[0] for row in (await session.execute(text(f"EXPLAIN {query}"))).all())
    assert index in plan, plan
