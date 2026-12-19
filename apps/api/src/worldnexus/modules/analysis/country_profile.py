"""Country intelligence profiles: what stored, sourced records say about one country.

Aggregates events that enrichment placed in the country (through the events
module's public read functions) with the source attribution of every event
listed. Counts and lists only: no scores, ratings or estimates, and a section
with no source behind it says so instead of showing a value.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.core.errors import AppError
from worldnexus.modules.analysis.schemas import (
    CategoryCount,
    CountryActivityOut,
    CountryOverview,
    CountryProfile,
    CountryRef,
    ProfileEvent,
    ProfileSection,
    RelatedCountry,
    RelatedOrganization,
    SourceAttribution,
    TimelineDay,
)
from worldnexus.modules.events import (
    EventDigest,
    categories_with_events,
    country_activity,
    country_category_activity,
    country_daily_counts,
    country_events,
    country_related,
)
from worldnexus.modules.geo import countries_by_alpha2, get_country, list_countries
from worldnexus.modules.sources import RecordSnapshot, record_snapshots

MAX_WINDOW_DAYS: Final = 365
SECTION_EVENTS: Final = 8
MAX_SOURCES_PER_EVENT: Final = 3


class CountryNotFoundError(AppError):
    status_code = 404
    title = "Country not found"
    code = "country_not_found"


@dataclass(frozen=True, slots=True)
class SectionSpec:
    key: str
    title: str
    categories: tuple[str, ...] | None  # None: every category
    note: str


SECTIONS: Final[tuple[SectionSpec, ...]] = (
    SectionSpec(
        "recent", "Recent news and events", None, "The newest events of every kind in the country."
    ),
    SectionSpec(
        "natural_disasters",
        "Natural disaster activity",
        ("natural-disaster",),
        "Earthquakes, floods, wildfires and other hazards reported by connected sources.",
    ),
    SectionSpec(
        "weather",
        "Weather",
        ("weather",),
        "Severe-weather events from connected sources. Forecasts and observations are not"
        " stored, so current conditions are not shown.",
    ),
    SectionSpec(
        "finance",
        "Financial and economic developments",
        ("finance",),
        "Finance events only. Economic indicator series (such as GDP, inflation or interest"
        " rates) have no connected source yet.",
    ),
    SectionSpec(
        "cybersecurity",
        "Cybersecurity advisories",
        ("cybersecurity",),
        "Cyber events from connected sources. National advisory feeds are not connected yet.",
    ),
    SectionSpec("technology", "Technology developments", ("technology",), "Technology events."),
    SectionSpec("energy", "Energy developments", ("energy",), "Energy events."),
)

UNAVAILABLE_FACTS: Final = (
    "Population, GDP and other reference statistics: no connected source.",
    "Political stability, risk or security scores: WorldNexus does not produce them.",
)


def window(days: int, now: datetime) -> tuple[datetime, datetime]:
    days = max(1, min(days, MAX_WINDOW_DAYS))
    return now - timedelta(days=days), now


def _http(url: str | None) -> str | None:
    return url if url and url.lower().startswith(("https://", "http://")) else None


def source_attribution(snapshot: RecordSnapshot) -> SourceAttribution:
    return SourceAttribution(
        source_name=snapshot.source_name,
        source_url=_http(snapshot.source_url),
        attribution=snapshot.source_attribution,
        license=snapshot.source_license,
        published_at=snapshot.published_at,
        fetched_at=snapshot.fetched_at,
    )


def _event(digest: EventDigest, snapshots: dict[uuid.UUID, RecordSnapshot]) -> ProfileEvent:
    sources = [
        source_attribution(snapshots[r]) for r in digest.source_record_ids if r in snapshots
    ][:MAX_SOURCES_PER_EVENT]
    return ProfileEvent(
        event_id=digest.id,
        title=digest.title,
        category=digest.category,
        subcategory=digest.subcategory,
        severity_level=digest.severity_level,
        status=digest.status,
        occurred_at=digest.occurred_at,
        last_seen_at=digest.last_seen_at,
        place_name=digest.place_name,
        sources=sources,
    )


def fill_timeline(
    rows: list[tuple[date, str, int]], start: datetime, end: datetime
) -> list[TimelineDay]:
    """One entry per UTC day of the window, zeros included, so gaps show as gaps."""
    by_day: dict[date, dict[str, int]] = {}
    for day, category, count in rows:
        by_day.setdefault(day, {})[category] = count
    days: list[TimelineDay] = []
    current = start.astimezone(UTC).date()
    last = end.astimezone(UTC).date()
    while current <= last:
        counts = by_day.get(current, {})
        days.append(TimelineDay(date=current, total=sum(counts.values()), by_category=counts))
        current += timedelta(days=1)
    return days


def section_status(event_count: int, categories: tuple[str, ...] | None, known: set[str]) -> str:
    if event_count:
        return "available"
    covered = bool(known) if categories is None else bool(known & set(categories))
    return "no_events" if covered else "unavailable"


async def country_profile(
    session: AsyncSession, code: str, *, days: int, now: datetime
) -> CountryProfile:
    country = await get_country(session, code)
    if country is None:
        raise CountryNotFoundError(f"No country with ISO code {code!r}.")
    start, end = window(days, now)
    activity = await country_category_activity(session, country.code, start=start, end=end)
    counts = {a.category: a for a in activity}
    known = await categories_with_events(session)

    listed: dict[str, list[EventDigest]] = {}
    for spec in SECTIONS:
        listed[spec.key] = await country_events(
            session,
            country.code,
            start=start,
            end=end,
            categories=spec.categories,
            limit=SECTION_EVENTS,
        )
    record_ids = {r for events in listed.values() for e in events for r in e.source_record_ids}
    snapshots = await record_snapshots(session, record_ids)

    sections: list[ProfileSection] = []
    for spec in SECTIONS:
        relevant = [a for a in activity if spec.categories is None or a.category in spec.categories]
        event_count = sum(a.events for a in relevant)
        seen = [a.last_seen_at for a in relevant if a.last_seen_at is not None]
        sections.append(
            ProfileSection(
                key=spec.key,
                title=spec.title,
                categories=list(spec.categories or ()),
                status=section_status(event_count, spec.categories, known),
                note=spec.note,
                event_count=event_count,
                last_updated_at=max(seen) if seen else None,
                events=[_event(d, snapshots) for d in listed[spec.key]],
            )
        )

    related_countries, organizations = await country_related(
        session, country.code, start=start, end=end
    )
    names = await countries_by_alpha2(session, [c for c, _ in related_countries])
    firsts = [a.first_occurred_at for a in activity if a.first_occurred_at is not None]
    seen_all = [a.last_seen_at for a in activity if a.last_seen_at is not None]
    return CountryProfile(
        country=CountryRef(code=country.code, alpha3=country.alpha3, name=country.name),
        window_start=start,
        window_end=end,
        generated_at=now,
        overview=CountryOverview(
            total_events=sum(a.events for a in activity),
            by_category=[
                CategoryCount(category=c, events=counts[c].events)
                for c in sorted(counts, key=lambda c: (-counts[c].events, c))
            ],
            first_event_at=min(firsts) if firsts else None,
            last_updated_at=max(seen_all) if seen_all else None,
            unavailable=list(UNAVAILABLE_FACTS),
        ),
        sections=sections,
        timeline=fill_timeline(
            await country_daily_counts(session, country.code, start=start, end=end), start, end
        ),
        related_countries=[
            RelatedCountry(code=c, name=names[c].name if c in names else None, shared_events=n)
            for c, n in related_countries
        ],
        related_organizations=[
            RelatedOrganization(name=name, events=n) for name, n in organizations
        ],
    )


async def countries_activity(
    session: AsyncSession, *, days: int, now: datetime
) -> list[CountryActivityOut]:
    """Countries with events in the window (by primary country), most active first."""
    start, end = window(days, now)
    rows = await country_activity(session, start=start, end=end)
    refs = await list_countries(session)
    names = {c.code: c.name for c in refs}
    out = [
        CountryActivityOut(
            code=r.code,
            name=names[r.code],
            events=r.events,
            last_seen_at=r.last_seen_at,
            lat=None if r.lat is None else round(r.lat, 3),
            lon=None if r.lon is None else round(r.lon, 3),
        )
        for r in rows
        if r.code in names
    ]
    return sorted(out, key=lambda c: (-c.events, c.name))


__all__ = [
    "MAX_WINDOW_DAYS",
    "SECTIONS",
    "CountryNotFoundError",
    "countries_activity",
    "country_profile",
    "fill_timeline",
    "section_status",
    "window",
]
