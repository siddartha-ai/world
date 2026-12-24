"""The events read API's services: filtered lists, globe points and event detail.

No HTTP types here (CLAUDE.md §3). Source provenance and country names come
from the ``sources`` and ``geo`` modules' public interfaces.
"""

import base64
import binascii
import re
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Final

import pycountry
from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.core.errors import AppError
from worldnexus.modules.events.articles import news_article
from worldnexus.modules.events.earthquakes import measured_earthquake
from worldnexus.modules.events.models import CountryMethod, EventSourceRole, SeverityLevel
from worldnexus.modules.events.read_repository import (
    Cursor,
    EventQuery,
    EventReadRepository,
    SummaryRow,
)
from worldnexus.modules.events.read_schemas import (
    CategoryOut,
    CategoryRef,
    ConfidenceOut,
    CountryRefOut,
    EventCategoryCount,
    EventDetail,
    EventEvidenceOut,
    EventPage,
    EventStats,
    EventSummary,
    LocationOut,
    OriginalLanguageOut,
    PageInfo,
    PointCollection,
    PointFeature,
    PointGeometry,
    PointOut,
    PointProperties,
    RelatedEvents,
    SeverityOut,
    SortOrder,
    SourceCount,
    SourceOut,
    SourceRecordOut,
    StatsTimeline,
    StatsTimelineBucket,
    StatsWindow,
)
from worldnexus.modules.events.repository import BoundingBox
from worldnexus.modules.events.taxonomy import TAXONOMY, CategoryCode
from worldnexus.modules.events.videos import article_videos
from worldnexus.modules.geo import alpha2_by_country_ids, country_ids_by_alpha2, country_name
from worldnexus.modules.sources import (
    RecordProvenance,
    SourceSummary,
    record_ids_from_sources,
    record_provenance,
    record_sources,
    source_summaries,
)

SUMMARY_DESCRIPTION_LENGTH: Final = 280
MAX_PAGE_SIZE: Final = 200
MAX_POINTS: Final = 10_000
DEFAULT_STATS_WINDOW: Final = timedelta(hours=24)
EARTHQUAKE_SLUG: Final = "earthquake"
# Timeline bucket sizes, smallest first; the first giving at most TARGET_BUCKETS wins.
BUCKET_SIZES: Final = tuple(
    timedelta(seconds=s)
    for s in (300, 900, 1800, 3600, 3 * 3600, 6 * 3600, 12 * 3600, 86400, 2 * 86400, 7 * 86400)
)
TARGET_BUCKETS: Final = 48
MAX_RELATED: Final = 50


class EventNotFoundError(AppError):
    status_code = 404
    title = "Event not found"
    code = "event_not_found"


class InvalidCursorError(AppError):
    status_code = 400
    title = "Invalid cursor"
    code = "invalid_cursor"


class UnknownCategoryError(AppError):
    status_code = 422
    title = "Unknown category"
    code = "unknown_category"


@dataclass(frozen=True, slots=True)
class EventFilters:
    """Validated request filters, before ids are resolved."""

    text: str | None = None
    categories: Sequence[str] = ()
    countries: Sequence[str] = ()
    severities: Sequence[SeverityLevel] = ()
    sources: Sequence[str] = ()
    start: datetime | None = None
    end: datetime | None = None
    bbox: BoundingBox | None = None
    first_seen_after: datetime | None = None
    min_severity_native: Decimal | None = None


# --- cursors ------------------------------------------------------------------------


def encode_cursor(cursor: Cursor) -> str:
    raw = f"{cursor.occurred_at.isoformat()}|{cursor.event_id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(value: str) -> Cursor:
    try:
        padded = value + "=" * (-len(value) % 4)
        occurred_at, event_id = base64.urlsafe_b64decode(padded).decode().split("|")
        moment = datetime.fromisoformat(occurred_at)
        if moment.tzinfo is None:
            raise ValueError("naive")
        return Cursor(occurred_at=moment, event_id=uuid.UUID(event_id))
    except (ValueError, binascii.Error, UnicodeDecodeError) as exc:
        raise InvalidCursorError(detail="The cursor is malformed; start again without it.") from exc


# --- filters -------------------------------------------------------------------------


def all_category_slugs() -> set[str]:
    slugs = {code.value for code in TAXONOMY}
    for definition in TAXONOMY.values():
        slugs.update(definition.subcategories)
    return slugs


async def resolve_query(session: AsyncSession, filters: EventFilters) -> EventQuery:
    """Turn slugs and codes into ids. Unknown categories are an error; unknown
    countries simply match nothing (the code is valid ISO but has no events)."""
    known = all_category_slugs()
    unknown = sorted(set(filters.categories) - known)
    if unknown:
        raise UnknownCategoryError(detail=f"Unknown category: {', '.join(unknown)}")
    repository = EventReadRepository(session)
    category_ids: list[uuid.UUID] = []
    if filters.categories:
        wanted = set(filters.categories)
        category_ids = [c.id for c in await repository.categories() if c.slug in wanted]
    codes = sorted({c.upper() for c in filters.countries})
    country_ids = list((await country_ids_by_alpha2(session, codes)).values()) if codes else []
    return EventQuery(
        text=filters.text,
        category_ids=category_ids,
        country_ids=country_ids,
        country_codes=codes,
        severities=filters.severities,
        source_record_ids=record_ids_from_sources(filters.sources) if filters.sources else None,
        start=filters.start,
        end=filters.end,
        bbox=filters.bbox,
        first_seen_after=filters.first_seen_after,
        min_severity_native=filters.min_severity_native,
    )


# --- shaping -------------------------------------------------------------------------


def _source_out(source: SourceSummary) -> SourceOut:
    return SourceOut(
        slug=source.slug,
        name=source.name,
        license=source.license,
        attribution=source.attribution,
        homepage_url=source.homepage_url,
        terms_url=source.terms_url,
        source_type=source.source_type,
    )


def _country(row: SummaryRow, source_codes: dict[uuid.UUID, str]) -> CountryRefOut | None:
    stated = source_codes.get(row.event.country_id) if row.event.country_id else None
    if stated:
        return CountryRefOut(code=stated, name=country_name(stated), method=CountryMethod.SOURCE)
    if row.derived_country_code and row.derived_country_method:
        return CountryRefOut(
            code=row.derived_country_code,
            name=country_name(row.derived_country_code),
            method=CountryMethod(row.derived_country_method),
        )
    return None


def _truncate(text: str | None, length: int) -> str | None:
    if text is None or len(text) <= length:
        return text
    return text[: length - 1].rstrip() + "…"


@dataclass(frozen=True, slots=True)
class _Context:
    provenance: dict[uuid.UUID, RecordProvenance]
    source_codes: dict[uuid.UUID, str]


async def _context(session: AsyncSession, rows: Iterable[SummaryRow]) -> _Context:
    rows = list(rows)
    record_ids = [r.origin_record_id for r in rows if r.origin_record_id]
    country_ids = [r.event.country_id for r in rows if r.event.country_id]
    return _Context(
        provenance=await record_provenance(session, record_ids),
        source_codes=await alpha2_by_country_ids(session, country_ids) if country_ids else {},
    )


def _summary(row: SummaryRow, context: _Context, *, full_description: bool = False) -> EventSummary:
    event = row.event
    origin = context.provenance.get(row.origin_record_id) if row.origin_record_id else None
    location = (
        PointOut(
            lat=row.lat,
            lon=row.lon,
            precision=row.precision,
            place_name=row.place_name,
        )
        if row.lat is not None and row.lon is not None and row.precision
        else None
    )
    return EventSummary(
        id=str(event.id),
        title=event.title,
        description=event.description
        if full_description
        else _truncate(event.description, SUMMARY_DESCRIPTION_LENGTH),
        category=CategoryRef(slug=row.category_slug, name=row.category_name),
        subcategory=CategoryRef(slug=row.subcategory_slug, name=row.subcategory_name)
        if row.subcategory_slug and row.subcategory_name
        else None,
        status=event.status,
        occurred_at=event.occurred_at,
        occurred_until=event.occurred_until,
        last_updated_at=event.last_updated_at,
        severity=SeverityOut(
            level=event.severity_level, native=event.severity_native, unit=event.severity_unit
        ),
        country=_country(row, context.source_codes),
        location=location,
        source=_source_out(origin.source) if origin else None,
        source_url=origin.source_url if origin else None,
        published_at=origin.published_at if origin else None,
        article=news_article(event.attributes),
        occurred_on_day_only=event.attributes.get("occurred_at_precision") == "day",
    )


# --- services ------------------------------------------------------------------------


async def list_events(
    session: AsyncSession,
    filters: EventFilters,
    *,
    sort: SortOrder = "newest",
    cursor: str | None = None,
    limit: int = 50,
) -> EventPage:
    """One page of events matching the filters, by occurrence time."""
    rows, context, page = await page_rows(session, filters, sort=sort, cursor=cursor, limit=limit)
    return EventPage(items=[_summary(r, context) for r in rows], page=page)


async def page_rows(
    session: AsyncSession,
    filters: EventFilters,
    *,
    sort: SortOrder,
    cursor: str | None,
    limit: int,
) -> tuple[list[SummaryRow], _Context, PageInfo]:
    """The rows of one keyset page, their provenance context and page info."""
    after = decode_cursor(cursor) if cursor else None
    query = await resolve_query(session, filters)
    rows = await EventReadRepository(session).page(
        query, newest_first=sort == "newest", after=after, limit=limit + 1
    )
    has_more = len(rows) > limit
    rows = rows[:limit]
    context = await _context(session, rows)
    last = rows[-1].event if rows else None
    next_cursor = (
        encode_cursor(Cursor(occurred_at=last.occurred_at, event_id=last.id))
        if has_more and last
        else None
    )
    return rows, context, PageInfo(next_cursor=next_cursor, limit=limit)


def page_sources(rows: Iterable[SummaryRow], context: _Context) -> list[SourceOut]:
    """The distinct sources of ``rows``' origin records, sorted by name, for attribution."""
    found: dict[str, SourceOut] = {}
    for row in rows:
        origin = context.provenance.get(row.origin_record_id) if row.origin_record_id else None
        if origin:
            found.setdefault(origin.source.slug, _source_out(origin.source))
    return sorted(found.values(), key=lambda s: s.name)


async def event_points(
    session: AsyncSession, filters: EventFilters, *, limit: int
) -> PointCollection:
    """The newest drawable events as GeoJSON points, with the sources to attribute."""
    query = await resolve_query(session, filters)
    rows, total = await EventReadRepository(session).points(
        query, limit=limit, record_sources=record_sources()
    )
    features = [
        PointFeature(
            id=str(row.event_id),
            geometry=PointGeometry(coordinates=(row.lon, row.lat)),
            properties=PointProperties(
                id=str(row.event_id),
                title=row.title,
                category=row.category_slug,
                subcategory=row.subcategory_slug,
                severity=row.severity,
                occurred_at=row.occurred_at,
                place_name=row.place_name,
                precision=row.precision,
            ),
        )
        for row in rows
    ]
    slugs = sorted({row.source_slug for row in rows if row.source_slug})
    sources = [_source_out(s) for s in await source_summaries(session, slugs)] if slugs else []
    return PointCollection(
        features=features,
        total=total,
        truncated=total > len(features),
        sources=sorted(sources, key=lambda s: s.name),
    )


async def get_event(session: AsyncSession, event_id: uuid.UUID) -> EventDetail:
    """One event with its locations, evidence and source records."""
    found = await EventReadRepository(session).detail(event_id)
    if found is None:
        raise EventNotFoundError(detail="No event has this id.")
    row = found.summary
    event = row.event
    links = sorted(event.sources, key=lambda s: (s.role != EventSourceRole.ORIGIN, s.created_at))
    provenance = await record_provenance(session, [link.source_record_id for link in links])
    location_country_ids = [loc.country_id for loc, _, _ in found.locations if loc.country_id]
    country_ids = [*location_country_ids, *([event.country_id] if event.country_id else [])]
    context = _Context(
        provenance=provenance,
        source_codes=await alpha2_by_country_ids(session, country_ids) if country_ids else {},
    )
    summary = _summary(row, context, full_description=True)
    confidence = (
        ConfidenceOut(
            score=event.confidence_score,
            level=event.confidence_level.value,
            method=event.confidence_method.value,
            rationale=event.confidence_rationale,
            model_name=event.confidence_model_name,
            assessed_at=event.confidence_assessed_at,
        )
        if event.confidence_score is not None
        and event.confidence_level is not None
        and event.confidence_method is not None
        and event.confidence_assessed_at is not None
        else None
    )
    return EventDetail(
        **summary.model_dump(),
        first_seen_at=event.first_seen_at,
        last_seen_at=event.last_seen_at,
        confidence=confidence,
        locations=[
            LocationOut(
                lat=lat,
                lon=lon,
                precision=loc.precision,
                place_name=loc.place_name,
                role=loc.role,
                is_primary=loc.is_primary,
                elevation_m=loc.elevation_m,
                country_code=context.source_codes.get(loc.country_id) if loc.country_id else None,
            )
            for loc, lat, lon in found.locations
        ],
        evidence=[
            EventEvidenceOut(
                kind=e.kind,
                uri=e.uri,
                title=e.title,
                publisher=e.publisher,
                retrieved_at=e.retrieved_at,
            )
            for e in sorted(event.evidence, key=lambda e: e.created_at)
        ],
        original_language=original_language(event.attributes),
        article_videos=article_videos(event.attributes),
        earthquake=measured_earthquake(event.attributes)
        if row.subcategory_slug == EARTHQUAKE_SLUG
        else None,
        source_records=[
            SourceRecordOut(
                role=link.role,
                external_id=p.external_id,
                source_url=p.source_url,
                published_at=p.published_at,
                source_updated_at=p.source_updated_at,
                fetched_at=p.fetched_at,
                source=_source_out(p.source),
            )
            for link in links
            if (p := provenance.get(link.source_record_id)) is not None
        ],
    )


_LANGUAGE_TAG = re.compile(r"^[a-z]{2,3}$")


def original_language(attributes: Mapping[str, object]) -> OriginalLanguageOut | None:
    """The source-reported language of the coded report, from the event's attributes."""
    tag = attributes.get("source_language")
    if not isinstance(tag, str) or not _LANGUAGE_TAG.match(tag):
        return None
    found = (
        pycountry.languages.get(alpha_2=tag)
        if len(tag) == 2
        else pycountry.languages.get(alpha_3=tag)
    )
    translated_by = attributes.get("source_translation")
    return OriginalLanguageOut(
        language=tag,
        language_name=str(found.name) if found is not None else None,
        translated_by=translated_by[:100] if isinstance(translated_by, str) else None,
    )


async def list_categories(session: AsyncSession) -> list[CategoryOut]:
    """The taxonomy: top-level categories with their subcategories."""
    categories = await EventReadRepository(session).categories()
    children: dict[uuid.UUID, list[CategoryRef]] = {}
    for c in categories:
        if c.parent_id is not None:
            children.setdefault(c.parent_id, []).append(CategoryRef(slug=c.slug, name=c.name))
    return [
        CategoryOut(
            slug=c.slug,
            name=c.name,
            description=c.description,
            subcategories=children.get(c.id, []),
        )
        for c in categories
        if c.parent_id is None
    ]


def bucket_size(span: timedelta) -> timedelta:
    """A readable bucket size giving about ``TARGET_BUCKETS`` buckets over ``span``."""
    for size in BUCKET_SIZES:
        if span / size <= TARGET_BUCKETS:
            return size
    days = -(-span.total_seconds() // (TARGET_BUCKETS * 86400))
    return timedelta(days=days)


def fill_timeline(
    start: datetime, end: datetime, size: timedelta, counts: Iterable[tuple[datetime, int]]
) -> list[StatsTimelineBucket]:
    """Every bucket from ``start`` to ``end``, with zero for buckets nothing fell in."""
    by_start = {when.astimezone(UTC): n for when, n in counts}
    buckets: list[StatsTimelineBucket] = []
    when = start.astimezone(UTC)
    while when < end:
        buckets.append(StatsTimelineBucket(start=when, count=by_start.get(when, 0)))
        when += size
    return buckets


async def event_stats(
    session: AsyncSession, filters: EventFilters, *, as_of: datetime | None = None
) -> EventStats:
    """Dashboard counts over stored events. The window defaults to the last 24 hours."""
    now = as_of or datetime.now(UTC)
    end = filters.end or now
    start = filters.start or end - DEFAULT_STATS_WINDOW
    query = replace(await resolve_query(session, filters), start=start, end=end)
    repository = EventReadRepository(session)
    size = bucket_size(end - start)
    rows = await repository.stats(
        query,
        earthquake_id=await repository.category_id(EARTHQUAKE_SLUG),
        record_sources=record_sources(),
        bucket=size,
    )
    weather = await repository.active_count(
        query, category_id=await repository.category_id(CategoryCode.WEATHER), as_of=now
    )
    sources = (
        {
            s.slug: s
            for s in await source_summaries(session, [slug for slug, _, _ in rows.by_source])
        }
        if rows.by_source
        else {}
    )
    return EventStats(
        as_of=now,
        window=StatsWindow(start=start, end=end),
        events_detected=rows.total,
        earthquakes=rows.earthquakes,
        active_weather_alerts=weather,
        countries_represented=rows.countries,
        by_category=[EventCategoryCount(slug=a, name=b, count=c) for a, b, c in rows.by_category],
        by_source=[
            SourceCount(source=_source_out(sources[slug]), count=n, last_seen_at=seen)
            for slug, n, seen in rows.by_source
            if slug in sources
        ],
        timeline=StatsTimeline(
            bucket_seconds=int(size.total_seconds()),
            buckets=fill_timeline(start, end, size, rows.timeline),
        ),
    )


@dataclass(frozen=True, slots=True)
class NotableEvent:
    event_id: uuid.UUID
    report_count: int


async def notable_events(
    session: AsyncSession, filters: EventFilters, *, limit: int
) -> list[NotableEvent]:
    """One event per group of reports, most severe first, then most reported, then
    newest. An ordering of stored facts, not a score."""
    rows = await EventReadRepository(session).notable(
        await resolve_query(session, filters), limit=limit
    )
    return [NotableEvent(event_id=event_id, report_count=n) for event_id, n in rows]


async def related_events(session: AsyncSession, event_id: uuid.UUID) -> RelatedEvents:
    """Other reports deduplication grouped with this event."""
    repository = EventReadRepository(session)
    if not await repository.event_exists(event_id):
        raise EventNotFoundError(detail="No event has this id.")
    cluster = await repository.cluster_of(event_id)
    if cluster is None:
        return RelatedEvents(cluster_id=None, report_count=1, items=[])
    rows = await repository.cluster_members(cluster.id, exclude=event_id, limit=MAX_RELATED)
    context = await _context(session, rows)
    return RelatedEvents(
        cluster_id=str(cluster.id),
        report_count=cluster.report_count,
        items=[_summary(r, context) for r in rows],
    )


async def event_sources(session: AsyncSession) -> list[SourceOut]:
    """Sources that reported at least one listed event, for filter controls."""
    slugs = await EventReadRepository(session).sources_with_events(record_sources())
    return [_source_out(s) for s in await source_summaries(session, slugs)] if slugs else []
