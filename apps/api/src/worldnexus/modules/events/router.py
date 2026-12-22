"""Events read routes (ADR-0008). HTTP concerns only: parsing, caching headers."""

import uuid
from dataclasses import replace
from typing import Annotated, Final

from fastapi import APIRouter, Query, Response
from fastapi.responses import StreamingResponse
from pydantic import AwareDatetime

from worldnexus.api.dependencies import DbSessionDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.core.errors import AppError
from worldnexus.modules.events import feeds, read_service, replay
from worldnexus.modules.events.feed_schemas import EventSources
from worldnexus.modules.events.models import SeverityLevel
from worldnexus.modules.events.read_schemas import (
    CategoryOut,
    EventDetail,
    EventPage,
    EventStats,
    EventTimeline,
    PointCollection,
    RelatedEvents,
    SortOrder,
    SourceOut,
)
from worldnexus.modules.events.repository import BoundingBox

router = APIRouter(prefix="/events", tags=["events"])

_SHORT_CACHE: Final = "private, max-age=15"
_MAX_FILTER_VALUES: Final = 50


class InvalidFilterError(AppError):
    status_code = 422
    title = "Invalid filter"
    code = "invalid_filter"


def _bbox(value: str | None) -> BoundingBox | None:
    if value is None:
        return None
    parts = value.split(",")
    try:
        min_lon, min_lat, max_lon, max_lat = (float(p) for p in parts)
        return BoundingBox(min_lat=min_lat, min_lon=min_lon, max_lat=max_lat, max_lon=max_lon)
    except ValueError as exc:
        raise InvalidFilterError(
            detail="bbox must be min_lon,min_lat,max_lon,max_lat in WGS 84 degrees"
            " (min_lon may exceed max_lon across the antimeridian)."
        ) from exc


Text = Annotated[
    str | None,
    Query(min_length=2, max_length=200, description="Words in the title or description"),
]
Categories = Annotated[
    list[str] | None,
    Query(
        alias="category",
        max_length=_MAX_FILTER_VALUES,
        description="Category or subcategory slug; repeat for several (any matches)",
    ),
]
Countries = Annotated[
    list[Annotated[str, Query(pattern=r"^[A-Za-z]{2}$")]] | None,
    Query(
        alias="country",
        max_length=_MAX_FILTER_VALUES,
        description="ISO 3166-1 alpha-2 code, stated by the source or derived by enrichment",
    ),
]
Severities = Annotated[
    list[SeverityLevel] | None,
    Query(alias="severity", max_length=5, description="Severity level; repeat for several"),
]
Sources = Annotated[
    list[Annotated[str, Query(pattern=r"^[a-z0-9][a-z0-9_-]*$", max_length=64)]] | None,
    Query(alias="source", max_length=_MAX_FILTER_VALUES, description="Source slug"),
]
Start = Annotated[
    AwareDatetime | None, Query(description="Occurred at or after (ISO 8601 with offset)")
]
End = Annotated[AwareDatetime | None, Query(description="Occurred before (ISO 8601 with offset)")]
Bbox = Annotated[
    str | None,
    Query(
        max_length=120,
        description="min_lon,min_lat,max_lon,max_lat (WGS 84); events with any location inside",
        examples=["68,6,98,36"],
    ),
]


def _filters(
    q: str | None,
    category: list[str] | None,
    country: list[str] | None,
    severity: list[SeverityLevel] | None,
    source: list[str] | None,
    start: AwareDatetime | None,
    end: AwareDatetime | None,
    bbox: str | None,
) -> read_service.EventFilters:
    if start and end and end <= start:
        raise InvalidFilterError(detail="end must be after start.")
    return read_service.EventFilters(
        text=q.strip() or None if q else None,
        categories=category or (),
        countries=country or (),
        severities=severity or (),
        sources=source or (),
        start=start,
        end=end,
        bbox=_bbox(bbox),
    )


@router.get("", summary="List events")
async def list_events(
    session: DbSessionDep,
    response: Response,
    q: Text = None,
    category: Categories = None,
    country: Countries = None,
    severity: Severities = None,
    source: Sources = None,
    start: Start = None,
    end: End = None,
    bbox: Bbox = None,
    first_seen_after: Annotated[
        AwareDatetime | None,
        Query(
            description="First stored by WorldNexus after this time (ISO 8601 with offset), "
            "whenever the event occurred: what is new since you last looked"
        ),
    ] = None,
    sort: Annotated[SortOrder, Query(description="By occurrence time")] = "newest",
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=read_service.MAX_PAGE_SIZE)] = 50,
) -> ApiResponse[EventPage]:
    """Events matching every given filter (values of one filter are alternatives),
    sorted by occurrence time, with cursor pagination. Retracted events are
    never listed. Each item names its source and attribution."""
    response.headers["Cache-Control"] = _SHORT_CACHE
    filters = replace(
        _filters(q, category, country, severity, source, start, end, bbox),
        first_seen_after=first_seen_after,
    )
    return envelope(
        await read_service.list_events(session, filters, sort=sort, cursor=cursor, limit=limit)
    )


@router.get("/points", summary="Event points for the globe")
async def event_points(
    session: DbSessionDep,
    response: Response,
    q: Text = None,
    category: Categories = None,
    country: Countries = None,
    severity: Severities = None,
    source: Sources = None,
    start: Start = None,
    end: End = None,
    bbox: Bbox = None,
    limit: Annotated[int, Query(ge=1, le=read_service.MAX_POINTS)] = 2000,
) -> ApiResponse[PointCollection]:
    """The newest matching events that have a usable primary point, as a GeoJSON
    FeatureCollection (coordinates `[lon, lat]`). `total` and `truncated` say
    whether more events matched than were returned. Events whose point
    enrichment flagged as suspect (for example 0,0) are left out."""
    response.headers["Cache-Control"] = _SHORT_CACHE
    filters = _filters(q, category, country, severity, source, start, end, bbox)
    return envelope(await read_service.event_points(session, filters, limit=limit))


@router.get("/timeline", summary="Event counts over time")
async def event_timeline(
    session: DbSessionDep,
    response: Response,
    start: Annotated[AwareDatetime, Query(description="Period start (ISO 8601 with offset)")],
    end: Annotated[AwareDatetime, Query(description="Period end, exclusive")],
    q: Text = None,
    category: Categories = None,
    country: Countries = None,
    severity: Severities = None,
    source: Sources = None,
    bbox: Bbox = None,
    bucket_seconds: Annotated[
        int | None,
        Query(ge=3600, le=31 * 86400, description="Bucket size; omit to pick one (about 240)"),
    ] = None,
) -> ApiResponse[EventTimeline]:
    """Events per time bucket by **occurrence** time, by top-level category, for
    [start, end). Every bucket in the period is listed, empty ones too, with
    whether connected sources were polled for it (`coverage`), so a gap in
    the data is not mistaken for a quiet period."""
    response.headers["Cache-Control"] = _SHORT_CACHE
    filters = _filters(q, category, country, severity, source, start, end, bbox)
    return envelope(await replay.event_timeline(session, filters, bucket_seconds=bucket_seconds))


@router.get(
    "/export",
    summary="Export events as CSV",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {}}, "description": "CSV, header row first"}},
)
async def export_events(
    session: DbSessionDep,
    q: Text = None,
    category: Categories = None,
    country: Countries = None,
    severity: Severities = None,
    source: Sources = None,
    start: Start = None,
    end: End = None,
    bbox: Bbox = None,
) -> StreamingResponse:
    """Matching events as CSV, oldest first, at most 10,000 rows, with occurrence
    and publication times in separate columns and each row's source, license
    and attribution. `X-Total-Count` gives all matches; `X-Export-Truncated`
    says whether rows were left out."""
    filters = _filters(q, category, country, severity, source, start, end, bbox)
    total = await replay.export_count(session, filters)
    return StreamingResponse(
        replay.export_csv(session, filters),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="worldnexus-events.csv"',
            "Cache-Control": "no-store",
            "X-Total-Count": str(total),
            "X-Export-Truncated": "true" if total > replay.MAX_EXPORT_ROWS else "false",
        },
    )


@router.get("/stats", summary="Event counts for the dashboard")
async def event_stats(
    session: DbSessionDep,
    response: Response,
    q: Text = None,
    category: Categories = None,
    country: Countries = None,
    severity: Severities = None,
    source: Sources = None,
    start: Start = None,
    end: End = None,
    bbox: Bbox = None,
) -> ApiResponse[EventStats]:
    """Counts over stored events in a time window (default: the last 24 hours):
    events detected, earthquakes, countries represented, events per category
    and per source, and a timeline. `active_weather_alerts` counts active
    weather events that have not ended yet, whatever the window."""
    response.headers["Cache-Control"] = _SHORT_CACHE
    filters = _filters(q, category, country, severity, source, start, end, bbox)
    return envelope(await read_service.event_stats(session, filters))


@router.get("/categories", summary="List event categories")
async def list_categories(
    session: DbSessionDep, response: Response
) -> ApiResponse[list[CategoryOut]]:
    """The event taxonomy: top-level categories and their subcategories."""
    response.headers["Cache-Control"] = "public, max-age=3600"
    return envelope(await read_service.list_categories(session))


@router.get("/sources", summary="List sources that reported events")
async def list_event_sources(
    session: DbSessionDep, response: Response
) -> ApiResponse[list[SourceOut]]:
    """Sources that first reported at least one listed event, sorted by name,
    with license and attribution. Use their slugs in the `source` filter."""
    response.headers["Cache-Control"] = "private, max-age=60"
    return envelope(await read_service.event_sources(session))


@router.get("/{event_id}/related", summary="Other reports of the same event")
async def related_events(
    event_id: uuid.UUID, session: DbSessionDep, response: Response
) -> ApiResponse[RelatedEvents]:
    """Other reports that deterministic deduplication grouped with this event
    (ADR-0021), newest first. Each keeps its own source. For correlated but
    different events see `/api/v1/analysis/events/{event_id}/correlations`."""
    response.headers["Cache-Control"] = _SHORT_CACHE
    return envelope(await read_service.related_events(session, event_id))


@router.get("/{event_id}", summary="Get one event")
async def get_event(
    event_id: uuid.UUID, session: DbSessionDep, response: Response
) -> ApiResponse[EventDetail]:
    """An event with its locations, evidence and every source record that reports
    it, each with the source's license and attribution."""
    response.headers["Cache-Control"] = _SHORT_CACHE
    return envelope(await read_service.get_event(session, event_id))


@router.get("/{event_id}/sources", summary="Sources of one event")
async def get_event_sources(
    event_id: uuid.UUID, session: DbSessionDep, response: Response
) -> ApiResponse[EventSources]:
    """Every stored source record that reports the event (origin first) and its
    evidence links, with the distinct sources and their license and attribution."""
    response.headers["Cache-Control"] = _SHORT_CACHE
    return envelope(await feeds.event_sources(session, event_id))
