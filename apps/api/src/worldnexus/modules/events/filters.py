"""Turning request filters into :class:`EventFilters`, shared by every route that takes them.

Plain values in, no HTTP types, so other modules' routers can offer the same
filters (the analysis module's briefing does).
"""

from collections.abc import Sequence
from datetime import datetime

from worldnexus.core.errors import AppError
from worldnexus.modules.events.models import SeverityLevel
from worldnexus.modules.events.read_service import EventFilters
from worldnexus.modules.events.repository import BoundingBox


class InvalidFilterError(AppError):
    status_code = 422
    title = "Invalid filter"
    code = "invalid_filter"


def parse_bbox(value: str | None) -> BoundingBox | None:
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


def event_filters(
    q: str | None,
    category: Sequence[str] | None,
    country: Sequence[str] | None,
    severity: Sequence[SeverityLevel] | None,
    source: Sequence[str] | None,
    start: datetime | None,
    end: datetime | None,
    bbox: str | None,
) -> EventFilters:
    if start and end and end <= start:
        raise InvalidFilterError(detail="end must be after start.")
    return EventFilters(
        text=q.strip() or None if q else None,
        categories=category or (),
        countries=country or (),
        severities=severity or (),
        sources=source or (),
        start=start,
        end=end,
        bbox=parse_bbox(bbox),
    )


__all__ = ["InvalidFilterError", "event_filters", "parse_bbox"]
