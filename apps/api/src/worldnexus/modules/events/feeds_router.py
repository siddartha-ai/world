"""Domain feed and event stream routes (ADR-0034). HTTP concerns only.

- ``GET /earthquakes``, ``GET /weather``, ``GET /news``: the events list narrowed to
  one kind of data, with the same filters, sorting and cursor pagination.
- ``GET /stream/events``: newly stored events as server-sent events.
"""

import json
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Final

from fastapi import APIRouter, Header, Query, Response
from fastapi.responses import StreamingResponse
from pydantic import AwareDatetime

from worldnexus.api.dependencies import DbSessionDep, SessionFactoryDep, SettingsDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.core.errors import AppError
from worldnexus.modules.events import feeds, read_service
from worldnexus.modules.events.feed_schemas import EarthquakePage, NewsPage, WeatherPage
from worldnexus.modules.events.filters import InvalidFilterError, event_filters
from worldnexus.modules.events.read_schemas import SortOrder
from worldnexus.modules.events.router import (
    Bbox,
    Categories,
    Countries,
    End,
    Severities,
    Sources,
    Start,
    Text,
)
from worldnexus.modules.events.stream import Heartbeat, StreamPosition, event_stream

router = APIRouter(tags=["feeds"])
stream_router = APIRouter(prefix="/stream", tags=["stream"])

_SHORT_CACHE: Final = "private, max-age=15"
_MAX_SINCE: Final = timedelta(hours=24)

Sort = Annotated[SortOrder, Query(description="By occurrence time")]
Cursor = Annotated[str | None, Query(max_length=200)]
Limit = Annotated[int, Query(ge=1, le=read_service.MAX_PAGE_SIZE)]


@router.get("/earthquakes", summary="List earthquakes")
async def list_earthquakes(
    session: DbSessionDep,
    response: Response,
    q: Text = None,
    country: Countries = None,
    severity: Severities = None,
    source: Sources = None,
    start: Start = None,
    end: End = None,
    bbox: Bbox = None,
    min_magnitude: Annotated[
        Decimal | None, Query(ge=-2, le=10, description="Lowest magnitude to include")
    ] = None,
    sort: Sort = "newest",
    cursor: Cursor = None,
    limit: Limit = 50,
) -> ApiResponse[EarthquakePage]:
    """Earthquake events with the magnitude, depth, review status and alerts the
    seismic network reported. Magnitude, type and depth are as published by the
    source (USGS); null when it gave none."""
    response.headers["Cache-Control"] = _SHORT_CACHE
    filters = event_filters(q, None, country, severity, source, start, end, bbox)
    if min_magnitude is not None:
        filters = replace(filters, min_severity_native=min_magnitude)
    return envelope(
        await feeds.list_earthquakes(session, filters, sort=sort, cursor=cursor, limit=limit)
    )


@router.get("/weather", summary="List weather events")
async def list_weather(
    session: DbSessionDep,
    response: Response,
    q: Text = None,
    country: Countries = None,
    severity: Severities = None,
    source: Sources = None,
    start: Start = None,
    end: End = None,
    bbox: Bbox = None,
    sort: Sort = "newest",
    cursor: Cursor = None,
    limit: Limit = 50,
) -> ApiResponse[WeatherPage]:
    """Weather events with the daily values the source reported. Open-Meteo items
    are model forecasts (`weather.forecast` is true), not observations or official
    warnings."""
    response.headers["Cache-Control"] = _SHORT_CACHE
    filters = event_filters(q, None, country, severity, source, start, end, bbox)
    return envelope(
        await feeds.list_weather(session, filters, sort=sort, cursor=cursor, limit=limit)
    )


@router.get("/news", summary="List news-reported events")
async def list_news(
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
    sort: Sort = "newest",
    cursor: Cursor = None,
    limit: Limit = 50,
) -> ApiResponse[NewsPage]:
    """Events reported by news and news-aggregator sources, each with a link to the
    report (`source_url`). WorldNexus stores no article text; see `note`."""
    response.headers["Cache-Control"] = _SHORT_CACHE
    filters = event_filters(q, category, country, severity, source, start, end, bbox)
    return envelope(await feeds.list_news(session, filters, sort=sort, cursor=cursor, limit=limit))


class StreamBusyError(AppError):
    status_code = 503
    title = "Service Unavailable"
    code = "stream_busy"


class _Slots:
    """Concurrent streams in this process."""

    open = 0


@stream_router.get(
    "/events",
    summary="Stream newly stored events",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "`text/event-stream`: `event: event` messages whose data is an "
            "EventSummary and whose id is the stream position",
            "content": {"text/event-stream": {}},
        }
    },
)
async def stream_events(
    session_factory: SessionFactoryDep,
    settings: SettingsDep,
    category: Categories = None,
    country: Countries = None,
    severity: Severities = None,
    source: Sources = None,
    since: Annotated[
        AwareDatetime | None,
        Query(description="Also send events first stored after this time (at most 24 h ago)"),
    ] = None,
    last_event_id: Annotated[
        str | None,
        Header(max_length=200, description="Resume after this stream position"),
    ] = None,
) -> StreamingResponse:
    """Server-sent events (`text/event-stream`) for events WorldNexus stores from now
    on (or after `since`, or after `Last-Event-ID` when reconnecting). Each message
    is `event: event`, an `id` to resume from and the event as JSON. A comment
    line is sent when a poll finds nothing. The server closes the stream after
    `STREAM_MAX_SECONDS`; reconnect with `Last-Event-ID`. Delivery is at least
    once: de-duplicate by event id."""
    now = datetime.now(UTC)
    if last_event_id:
        start_at = StreamPosition.decode(last_event_id)
    elif since is not None:
        if since < now - _MAX_SINCE or since > now:
            raise InvalidFilterError(detail="since must be within the last 24 hours.")
        start_at = StreamPosition.at(since)
    else:
        start_at = StreamPosition.at(now)
    filters = event_filters(None, category, country, severity, source, None, None, None)
    if _Slots.open >= settings.stream_max_connections:
        raise StreamBusyError(detail="Too many open event streams; try again shortly.")

    async def body() -> AsyncIterator[str]:
        _Slots.open += 1
        try:
            yield f"retry: {int(settings.stream_poll_seconds * 1000)}\n\n"
            async for item in event_stream(
                session_factory,
                filters,
                start=start_at,
                poll_seconds=settings.stream_poll_seconds,
                max_seconds=settings.stream_max_seconds,
            ):
                if isinstance(item, Heartbeat):
                    yield ": no new events\n\n"
                    continue
                data = json.dumps(item.event.model_dump(mode="json"), separators=(",", ":"))
                yield f"event: event\nid: {item.position.encode()}\ndata: {data}\n\n"
        finally:
            _Slots.open -= 1

    return StreamingResponse(
        body(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
