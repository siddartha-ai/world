"""What the stored events say about one country, for country intelligence profiles.

Read-only aggregates over events that enrichment placed in the country
(``country_codes``, ADR-0021); retracted events are left out. Nothing here
estimates or scores anything: it counts and lists stored events.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.modules.events.country_repository import CountryRepository
from worldnexus.modules.events.digests import EventDigest, event_digests

MAX_COUNTRY_EVENTS: Final = 50
MAX_RELATED_NAMES: Final = 25


@dataclass(frozen=True, slots=True)
class CategoryActivity:
    category: str
    events: int
    first_occurred_at: datetime | None
    last_seen_at: datetime | None


@dataclass(frozen=True, slots=True)
class CountryActivity:
    """Activity of one primary country, for the geographic selector."""

    code: str
    events: int
    last_seen_at: datetime
    lat: float | None  # mean of the events' precise points; None without any
    lon: float | None


def _code(value: str) -> str:
    return value.strip().upper()


async def country_category_activity(
    session: AsyncSession, code: str, *, start: datetime, end: datetime
) -> list[CategoryActivity]:
    rows = await CountryRepository(session).category_counts(_code(code), start, end)
    return [CategoryActivity(*row) for row in rows]


async def country_events(
    session: AsyncSession,
    code: str,
    *,
    start: datetime,
    end: datetime,
    categories: Sequence[str] | None = None,
    limit: int = 10,
    offset: int = 0,
) -> list[EventDigest]:
    """The country's events, newest occurrence first, optionally in ``categories``; skip
    the first ``offset`` (for paging)."""
    ids = await CountryRepository(session).event_ids(
        _code(code),
        start,
        end,
        categories=None if categories is None else sorted(set(categories)),
        limit=min(limit, MAX_COUNTRY_EVENTS),
        offset=max(0, offset),
    )
    found = await event_digests(session, ids)
    return [found[i] for i in ids if i in found]


async def country_daily_counts(
    session: AsyncSession, code: str, *, start: datetime, end: datetime
) -> list[tuple[date, str, int]]:
    """(UTC day, category, events), only days and categories that have events."""
    return await CountryRepository(session).daily_counts(_code(code), start, end)


async def country_related(
    session: AsyncSession, code: str, *, start: datetime, end: datetime
) -> tuple[list[tuple[str, int]], list[tuple[str, int]]]:
    """Other countries the same events name, and organizations the sources named,
    each with the number of events, most frequent first."""
    repository = CountryRepository(session)
    countries = await repository.co_countries(_code(code), start, end, limit=MAX_RELATED_NAMES)
    organizations = await repository.organizations(_code(code), start, end, limit=MAX_RELATED_NAMES)
    return countries, organizations


async def categories_with_events(session: AsyncSession) -> set[str]:
    """Top-level categories any connected source has produced events for."""
    return await CountryRepository(session).categories_with_events()


async def country_activity(
    session: AsyncSession, *, start: datetime, end: datetime
) -> list[CountryActivity]:
    rows = await CountryRepository(session).activity(start, end)
    return [CountryActivity(*row) for row in rows]


__all__ = [
    "MAX_COUNTRY_EVENTS",
    "CategoryActivity",
    "CountryActivity",
    "categories_with_events",
    "country_activity",
    "country_category_activity",
    "country_daily_counts",
    "country_events",
    "country_related",
]
