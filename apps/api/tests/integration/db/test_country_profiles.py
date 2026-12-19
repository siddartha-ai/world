"""Country intelligence profiles on real PostGIS, with SYNTHETIC reports.

Checks country filtering (an event belongs to every country enrichment lists),
aggregation (counts, timeline, related countries and organizations), source
attribution, and honest unavailable sections.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.fixtures.synthetic_reports import FIXTURE_NOW, OCCURRED, offset_lat, report
from tests.integration.db.factories import make_record, make_source
from worldnexus.modules.analysis.country_profile import (
    CountryNotFoundError,
    countries_activity,
    country_profile,
)
from worldnexus.modules.events.processing import process_event
from worldnexus.modules.events.service import record_canonical_event

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


class Events:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.sources: dict[str, Any] = {}  # Any: Source rows from the factory

    async def add(self, external_id: str, **values: Any) -> uuid.UUID:  # Any: report() kwargs
        slug = values.setdefault("source", "fixture-feed")
        if slug not in self.sources:
            self.sources[slug] = await make_source(self.session, slug=slug)
        await make_record(self.session, self.sources[slug], external_id=external_id)
        stored = await record_canonical_event(self.session, report(external_id, **values))
        await process_event(self.session, stored.id, now=FIXTURE_NOW)
        return stored.id


def _org(name: str, *, country: str | None = None) -> dict[str, Any]:  # Any: JSON
    entity: dict[str, Any] = {"name": name, "entity_type": "organization", "role": "actor"}
    if country:
        entity["country_code"] = country
    return entity


@pytest.fixture
async def world(session: AsyncSession) -> dict[str, uuid.UUID]:
    events = Events(session)
    return {
        "quake": await events.add(
            "fixture-cp-1",
            title="FIXTURE: Earthquake near Fixtureville",
            category="natural-disaster",
            subcategory="earthquake",
            precision="exact",
            country_code="UA",
            source="fixture-seismic",
        ),
        "outage": await events.add(
            "fixture-cp-2",
            title="FIXTURE: Power outage in Fixtureville",
            category="energy",
            subcategory="power-outage",
            lat=offset_lat(30),
            country_code="UA",
            occurred_at=OCCURRED - timedelta(days=2),
            entities=[_org("Fixture Grid Operator")],
        ),
        "talks": await events.add(
            "fixture-cp-3",
            title="FIXTURE: Talks between two capitals",
            category="geopolitics",
            subcategory="diplomacy",
            lat=offset_lat(500),
            country_code="PL",
            entities=[_org("Fixture Grid Operator"), _org("Fixture Ministry", country="UA")],
        ),
        "elsewhere": await events.add(
            "fixture-cp-4",
            title="FIXTURE: Flood in another country",
            category="natural-disaster",
            subcategory="flood",
            lat=offset_lat(2000),
            country_code="BR",
        ),
        "old": await events.add(
            "fixture-cp-5",
            title="FIXTURE: Old storm",
            category="weather",
            subcategory="tropical-cyclone",
            country_code="UA",
            occurred_at=OCCURRED - timedelta(days=60),
        ),
    }


async def test_profile_counts_only_the_countrys_events_in_the_window(
    session: AsyncSession, world: dict[str, uuid.UUID]
) -> None:
    profile = await country_profile(session, "ua", days=30, now=FIXTURE_NOW)

    assert profile.country.code == "UA" and profile.country.alpha3 == "UKR"
    sections = {s.key: s for s in profile.sections}
    recent_ids = {e.event_id for e in sections["recent"].events}
    # The quake and outage are placed in UA; the talks name UA too; the Brazilian flood
    # and the 60-day-old storm are outside the country or the window.
    assert recent_ids == {world["quake"], world["outage"], world["talks"]}
    assert profile.overview.total_events == 3
    assert {c.category: c.events for c in profile.overview.by_category} == {
        "natural-disaster": 1,
        "energy": 1,
        "geopolitics": 1,
    }
    assert [e.event_id for e in sections["natural_disasters"].events] == [world["quake"]]
    assert sections["natural_disasters"].status == "available"
    assert sections["energy"].event_count == 1

    # Weather events exist (the old storm), just not in this window: no_events.
    assert sections["weather"].status == "no_events"
    # No source has produced any cyber event at all: unavailable, never a made-up value.
    assert sections["cybersecurity"].status == "unavailable"
    assert sections["cybersecurity"].events == []
    assert any("not produce" in fact for fact in profile.overview.unavailable)

    # Every listed event carries its source and fetch time.
    quake = sections["natural_disasters"].events[0]
    assert quake.sources and quake.sources[0].source_name
    assert quake.sources[0].fetched_at is not None
    assert sections["recent"].last_updated_at is not None


async def test_profile_aggregates_timeline_and_related_names(
    session: AsyncSession, world: dict[str, uuid.UUID]
) -> None:
    profile = await country_profile(session, "UKR", days=30, now=FIXTURE_NOW)

    assert len(profile.timeline) == 31  # every day of the window, gaps included
    assert sum(day.total for day in profile.timeline) == 3
    busiest = {d.date: d for d in profile.timeline if d.total}
    assert busiest[OCCURRED.date()].by_category == {"natural-disaster": 1, "geopolitics": 1}
    assert busiest[(OCCURRED - timedelta(days=2)).date()].total == 1

    assert [(c.code, c.name, c.shared_events) for c in profile.related_countries] == [
        ("PL", "Poland", 1)
    ]
    assert [(o.name, o.events) for o in profile.related_organizations] == [
        ("Fixture Grid Operator", 2),
        ("Fixture Ministry", 1),
    ]


async def test_activity_lists_primary_countries_with_their_mean_point(
    session: AsyncSession, world: dict[str, uuid.UUID]
) -> None:
    activity = {a.code: a for a in await countries_activity(session, days=30, now=FIXTURE_NOW)}
    assert set(activity) == {"UA", "PL", "BR"}
    assert activity["UA"].events == 2
    assert activity["UA"].name == "Ukraine"


async def test_unknown_country_is_not_found(session: AsyncSession) -> None:
    with pytest.raises(CountryNotFoundError):
        await country_profile(session, "XX", days=30, now=FIXTURE_NOW)


async def test_profile_api_validates_and_serves(
    db_api_client: httpx2.AsyncClient, session: AsyncSession, world: dict[str, uuid.UUID]
) -> None:
    response = await db_api_client.get("/api/v1/countries/UA/profile?days=365")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["country"]["name"] == "Ukraine"
    # The API reads at the real time, so compare with the service over the same window.
    expected = await country_profile(session, "UA", days=365, now=datetime.now(UTC))
    assert data["overview"]["total_events"] == expected.overview.total_events
    assert {s["key"] for s in data["sections"]} >= {"recent", "weather", "cybersecurity"}

    assert (await db_api_client.get("/api/v1/countries/XX/profile")).status_code == 404
    assert (await db_api_client.get("/api/v1/countries/UA/profile?days=0")).status_code == 422
    assert (await db_api_client.get("/api/v1/countries/UA/profile?days=400")).status_code == 422
    activity = await db_api_client.get("/api/v1/countries/activity?days=365")
    assert activity.status_code == 200
    assert {c["code"] for c in activity.json()["data"]} >= {"UA", "PL", "BR"}
