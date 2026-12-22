"""Historical replay services (ADR-0033): event density over time with ingestion
coverage, and CSV export of filtered records.

No HTTP types here. Counting happens in SQL (``date_bin`` grouped by bucket and
category); exports page through the same keyset query as the list endpoint, so
neither loads the whole table.
"""

import csv
import io
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.core.errors import AppError
from worldnexus.modules.events.read_repository import Cursor, EventReadRepository
from worldnexus.modules.events.read_schemas import (
    CategoryTotal,
    Coverage,
    CoverageWindow,
    EventTimeline,
    SourceCoverageOut,
    TimelineBucket,
)
from worldnexus.modules.events.read_service import (
    EventFilters,
    _context,
    _summary,
    resolve_query,
)
from worldnexus.modules.sources import SourceCoverage, ingestion_coverage

# Bucket sizes the timeline picks from, smallest first.
BUCKET_STEPS: Final = (
    timedelta(hours=1),
    timedelta(hours=3),
    timedelta(hours=6),
    timedelta(hours=12),
    timedelta(days=1),
    timedelta(days=7),
)
TARGET_BUCKETS: Final = 240
MAX_BUCKETS: Final = 1000
MAX_EXPORT_ROWS: Final = 10_000
EXPORT_PAGE: Final = 500


class InvalidTimelineError(AppError):
    status_code = 422
    title = "Invalid timeline"
    code = "invalid_timeline"


def choose_step(start: datetime, end: datetime, bucket_seconds: int | None) -> timedelta:
    """The requested bucket size if it gives at most MAX_BUCKETS buckets, else the smallest
    standard size giving at most TARGET_BUCKETS."""
    span = end - start
    if bucket_seconds is not None:
        step = timedelta(seconds=bucket_seconds)
        if span / step > MAX_BUCKETS:
            raise InvalidTimelineError(
                detail=f"That bucket size gives more than {MAX_BUCKETS} buckets; use a larger one."
            )
        return step
    for step in BUCKET_STEPS:
        if span / step <= TARGET_BUCKETS:
            return step
    step = BUCKET_STEPS[-1]
    if span / step > MAX_BUCKETS:
        raise InvalidTimelineError(detail="The period is too long for a timeline.")
    return step


def bucket_coverage(start: datetime, end: datetime, sources: list[SourceCoverage]) -> Coverage:
    """How much of [start, end) the sources' fetch windows cover."""
    windows = sorted(w for s in sources for w in s.windows)
    covered = timedelta()
    cursor = start
    for w_start, w_end in windows:
        lo, hi = max(w_start, cursor), min(w_end, end)
        if hi > lo:
            covered += hi - lo
            cursor = hi
    if covered >= end - start:
        return "covered"
    if any(s.unknown_at(start) for s in sources):
        return "unknown"
    return "partial" if covered > timedelta() else "not_covered"


async def event_timeline(
    session: AsyncSession, filters: EventFilters, *, bucket_seconds: int | None = None
) -> EventTimeline:
    """Counts per bucket of occurrence time for [filters.start, filters.end)."""
    if filters.start is None or filters.end is None:
        raise InvalidTimelineError(detail="start and end are required.")
    start, end = filters.start, filters.end
    step = choose_step(start, end, bucket_seconds)
    query = await resolve_query(session, filters)
    repository = EventReadRepository(session)
    counts = await repository.histogram(query, origin=start, step=step)
    earliest, latest = await repository.occurred_bounds(replace(query, start=None, end=None))
    sources = await ingestion_coverage(session, start, end)

    by_bucket: dict[datetime, dict[str, int]] = {}
    totals: dict[str, int] = {}
    for bucket_start, category, n in counts:
        by_bucket.setdefault(bucket_start, {})[category] = n
        totals[category] = totals.get(category, 0) + n
    buckets = []
    moment = start
    while moment < end:
        upper = min(moment + step, end)
        categories = by_bucket.get(moment, {})
        buckets.append(
            TimelineBucket(
                start=moment,
                end=upper,
                total=sum(categories.values()),
                by_category=categories,
                coverage=bucket_coverage(moment, upper, sources),
            )
        )
        moment = upper
    return EventTimeline(
        start=start,
        end=end,
        bucket_seconds=int(step.total_seconds()),
        total=sum(totals.values()),
        by_category=[
            CategoryTotal(category=c, events=n)
            for c, n in sorted(totals.items(), key=lambda item: (-item[1], item[0]))
        ],
        buckets=buckets,
        earliest_event_at=earliest,
        latest_event_at=latest,
        sources=[
            SourceCoverageOut(
                slug=s.slug,
                name=s.name,
                windows=[CoverageWindow(start=a, end=b) for a, b in s.windows],
                windowless=s.windowless,
            )
            for s in sources
        ],
    )


EXPORT_COLUMNS: Final = (
    "id",
    "title",
    "category",
    "subcategory",
    "severity",
    "status",
    "occurred_at",
    "occurred_until",
    "published_at",
    "last_updated_at",
    "country_code",
    "country_method",
    "lat",
    "lon",
    "place_name",
    "source",
    "source_url",
    "license",
    "attribution",
)


def _cell(value: object) -> str:
    """Text for one CSV cell; text that a spreadsheet would run as a formula is prefixed."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat()
    text = str(value)
    if isinstance(value, str) and text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


async def export_count(session: AsyncSession, filters: EventFilters) -> int:
    return await EventReadRepository(session).count(await resolve_query(session, filters))


async def export_csv(
    session: AsyncSession, filters: EventFilters, *, limit: int = MAX_EXPORT_ROWS
) -> AsyncIterator[str]:
    """CSV text (header first), oldest event first, at most ``limit`` rows."""
    query = await resolve_query(session, filters)
    repository = EventReadRepository(session)
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")

    def flush() -> str:
        text = buffer.getvalue()
        buffer.seek(0)
        buffer.truncate()
        return text

    writer.writerow(EXPORT_COLUMNS)
    yield flush()
    after: Cursor | None = None
    written = 0
    while written < limit:
        rows = await repository.page(
            query, newest_first=False, after=after, limit=min(EXPORT_PAGE, limit - written)
        )
        if not rows:
            break
        context = await _context(session, rows)
        for row in rows:
            item = _summary(row, context, full_description=False)
            writer.writerow(
                [
                    _cell(v)
                    for v in (
                        item.id,
                        item.title,
                        item.category.slug,
                        item.subcategory.slug if item.subcategory else None,
                        item.severity.level.value,
                        item.status.value,
                        item.occurred_at,
                        item.occurred_until,
                        item.published_at,
                        item.last_updated_at,
                        item.country.code if item.country else None,
                        item.country.method.value if item.country else None,
                        item.location.lat if item.location else None,
                        item.location.lon if item.location else None,
                        item.location.place_name if item.location else None,
                        item.source.name if item.source else None,
                        item.source_url,
                        item.source.license if item.source else None,
                        item.source.attribution if item.source else None,
                    )
                ]
            )
        written += len(rows)
        last = rows[-1].event
        after = Cursor(occurred_at=last.occurred_at, event_id=last.id)
        yield flush()
