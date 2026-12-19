"""Domain feeds over stored events: earthquakes, weather and news (ADR-0034).

Each feed is the events list narrowed to one kind of data, with values parsed
from the event's stored ``attributes``. Attributes are provider JSON, so every
value is type-checked and bounded here; anything unexpected becomes null.
"""

import math
import re
import uuid
from collections.abc import Mapping
from dataclasses import replace
from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.modules.events.feed_schemas import (
    Earthquake,
    EarthquakeDetails,
    EarthquakePage,
    EventSources,
    MeasuredValue,
    NewsPage,
    WeatherDetails,
    WeatherEvent,
    WeatherPage,
)
from worldnexus.modules.events.read_schemas import PageInfo, SortOrder, SourceOut
from worldnexus.modules.events.read_service import (
    EventFilters,
    _summary,
    get_event,
    page_rows,
    page_sources,
)
from worldnexus.modules.sources import sources_of_types

EARTHQUAKE_CATEGORY: Final = "earthquake"
WEATHER_CATEGORY: Final = "weather"
NEWS_SOURCE_TYPES: Final = ("news", "aggregator")
NEWS_NOTE: Final = (
    "Events reported by news and news-aggregator sources (for example GDELT, which codes "
    "events from news articles by machine). Each item links to the report it came from; "
    "WorldNexus stores no article text, and a machine-coded event may misread its article."
)

_MAX_TEXT: Final = 32
_MAX_VARIABLES: Final = 30
_VARIABLE_NAME: Final = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _integer(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _text(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()[:_MAX_TEXT]


def earthquake_details(attributes: Mapping[str, object]) -> EarthquakeDetails:
    tsunami = attributes.get("tsunami_flag")
    return EarthquakeDetails(
        magnitude=_number(attributes.get("magnitude")),
        magnitude_type=_text(attributes.get("magnitude_type")),
        depth_km=_number(attributes.get("depth_km")),
        review_status=_text(attributes.get("review_status")),
        tsunami_flag=tsunami if isinstance(tsunami, bool) else None,
        felt_reports=_integer(attributes.get("felt_reports")),
        significance=_integer(attributes.get("significance")),
        pager_alert=_text(attributes.get("pager_alert")),
        mmi=_number(attributes.get("mmi")),
    )


def weather_details(attributes: Mapping[str, object]) -> WeatherDetails:
    variables: dict[str, MeasuredValue] = {}
    for name, entry in attributes.items():
        if len(variables) >= _MAX_VARIABLES:
            break
        if not _VARIABLE_NAME.fullmatch(name) or not isinstance(entry, Mapping):
            continue
        value = _number(entry.get("value"))
        if value is not None:
            variables[name] = MeasuredValue(value=value, unit=_text(entry.get("unit")))
    return WeatherDetails(
        forecast=attributes.get("forecast") is True,
        wmo_weather_code=_integer(attributes.get("wmo_weather_code")),
        variables=variables,
    )


async def list_earthquakes(
    session: AsyncSession,
    filters: EventFilters,
    *,
    sort: SortOrder,
    cursor: str | None,
    limit: int,
) -> EarthquakePage:
    narrowed = replace(filters, categories=(EARTHQUAKE_CATEGORY,))
    rows, context, page = await page_rows(session, narrowed, sort=sort, cursor=cursor, limit=limit)
    return EarthquakePage(
        items=[
            Earthquake(
                **_summary(row, context).model_dump(),
                earthquake=earthquake_details(row.event.attributes),
            )
            for row in rows
        ],
        page=page,
        sources=page_sources(rows, context),
    )


async def list_weather(
    session: AsyncSession,
    filters: EventFilters,
    *,
    sort: SortOrder,
    cursor: str | None,
    limit: int,
) -> WeatherPage:
    narrowed = replace(filters, categories=(WEATHER_CATEGORY,))
    rows, context, page = await page_rows(session, narrowed, sort=sort, cursor=cursor, limit=limit)
    return WeatherPage(
        items=[
            WeatherEvent(
                **_summary(row, context).model_dump(),
                weather=weather_details(row.event.attributes),
            )
            for row in rows
        ],
        page=page,
        sources=page_sources(rows, context),
    )


async def list_news(
    session: AsyncSession,
    filters: EventFilters,
    *,
    sort: SortOrder,
    cursor: str | None,
    limit: int,
) -> NewsPage:
    news_sources = await sources_of_types(session, NEWS_SOURCE_TYPES)
    slugs = [s.slug for s in news_sources]
    if filters.sources:
        slugs = [s for s in slugs if s in set(filters.sources)]
    searched = [
        SourceOut(
            slug=s.slug,
            name=s.name,
            license=s.license,
            attribution=s.attribution,
            homepage_url=s.homepage_url,
            terms_url=s.terms_url,
            source_type=s.source_type,
        )
        for s in news_sources
        if s.slug in slugs
    ]
    if not slugs:
        return NewsPage(
            items=[], page=PageInfo(next_cursor=None, limit=limit), sources=[], note=NEWS_NOTE
        )
    rows, context, page = await page_rows(
        session, replace(filters, sources=tuple(slugs)), sort=sort, cursor=cursor, limit=limit
    )
    return NewsPage(
        items=[_summary(row, context) for row in rows],
        page=page,
        sources=searched,
        note=NEWS_NOTE,
    )


async def event_sources(session: AsyncSession, event_id: uuid.UUID) -> EventSources:
    """The source records and evidence behind one event, with distinct sources."""
    detail = await get_event(session, event_id)
    distinct: dict[str, SourceOut] = {}
    for record in detail.source_records:
        distinct.setdefault(record.source.slug, record.source)
    return EventSources(
        event_id=detail.id,
        title=detail.title,
        source_records=detail.source_records,
        evidence=detail.evidence,
        sources=sorted(distinct.values(), key=lambda s: s.name),
    )
