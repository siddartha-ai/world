"""Risk indicators (ADR-0041) on real PostGIS, with SYNTHETIC reports.

Checks the window counts per country and category, polling coverage, the usual
range, the severity mix, concentration, the overview and the API's honesty about
what it cannot compute.
"""

import uuid
from datetime import timedelta
from typing import Any

import httpx2
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.fixtures.synthetic_reports import FIXTURE_NOW, offset_lat, report
from tests.integration.db.factories import make_record, make_source
from worldnexus.modules.events.processing import process_event
from worldnexus.modules.events.service import record_canonical_event
from worldnexus.modules.risk.service import country_risk, database_series, risk_overview
from worldnexus.modules.sources.models import IngestionRun, RunStatus, Source

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

END = FIXTURE_NOW.replace(minute=0)
WEEK = timedelta(days=7)


class Events:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.sources: dict[str, Source] = {}
        self.n = 0

    async def source(self, slug: str) -> Source:
        if slug not in self.sources:
            self.sources[slug] = await make_source(self.session, slug=slug)
        return self.sources[slug]

    async def add(self, **values: Any) -> uuid.UUID:  # Any: report() kwargs
        self.n += 1
        external_id = f"fixture-risk-{self.n}"
        slug = values.setdefault("source", "fixture-risk-feed")
        await make_record(self.session, await self.source(slug), external_id=external_id)
        stored = await record_canonical_event(self.session, report(external_id, **values))
        await process_event(self.session, stored.id, now=FIXTURE_NOW)
        return stored.id

    async def polled(self, slug: str, start: Any, end: Any) -> None:  # Any: datetimes
        self.session.add(
            IngestionRun(
                source_id=(await self.source(slug)).id,
                status=RunStatus.SUCCEEDED,
                window_start=start,
                window_end=end,
                started_at=end,
                finished_at=end,
            )
        )
        await self.session.flush()


@pytest.fixture
async def world(session: AsyncSession) -> Events:
    events = Events(session)
    # One quake a week for the eight baseline weeks, six in the current week (four
    # rated severe, one minor, one unrated).
    for week in range(1, 9):
        await events.add(
            title=f"FIXTURE: Weekly quake {week}",
            category="natural-disaster",
            subcategory="earthquake",
            country_code="UA",
            occurred_at=END - WEEK * week - timedelta(days=3),
        )
    for i, level in enumerate(["severe", "severe", "severe", "severe", "minor", None]):
        await events.add(
            title=f"FIXTURE: Quake this week {i}",
            category="natural-disaster",
            subcategory="earthquake",
            country_code="UA",
            occurred_at=END - timedelta(days=1, hours=i),
            **({"severity": {"level": level}} if level else {}),
        )
    # Somewhere else, same category, for concentration.
    for i in range(2):
        await events.add(
            title=f"FIXTURE: Flood elsewhere {i}",
            category="natural-disaster",
            subcategory="flood",
            lat=offset_lat(2000),
            country_code="BR",
            occurred_at=END - timedelta(days=2, hours=i),
        )
    # Polled for the whole horizon (nine weeks).
    await events.polled("fixture-risk-feed", END - WEEK * 9, END)
    return events


async def test_activity_above_the_usual_range_with_inputs(
    session: AsyncSession, world: Events
) -> None:
    risk = await country_risk(session, "ua", window_days=7, now=FIXTURE_NOW)

    assert risk.country.code == "UA"
    assert risk.window.end == END and risk.window.days == 7
    assert risk.baseline_start == END - WEEK * 9
    (quakes,) = risk.categories
    assert quakes.category == "natural-disaster"
    assert quakes.sources == ["fixture-risk-feed"]
    activity = quakes.activity
    assert activity.state == "above_usual"
    assert activity.observed == 6
    assert activity.baseline == [1] * 8
    assert activity.coverage == 1.0
    assert activity.usual is not None
    assert activity.usual.distribution == "poisson"
    assert activity.usual.expected == pytest.approx(8.5 / 8)
    assert activity.usual.upper < 6
    assert activity.ratio == pytest.approx(6 / (8.5 / 8))

    assert quakes.severity.state == "stated"
    assert (quakes.severity.rated, quakes.severity.severe_or_extreme) == (5, 4)
    assert quakes.severity.unrated == 1
    assert quakes.severity.lower is not None and quakes.severity.lower < 0.8
    assert quakes.concentration.country_events == 14
    assert quakes.concentration.world_events == 16

    assert risk.dependencies.status == "unavailable"
    assert any("not forecasts" in line for line in risk.limitations)


async def test_windows_without_polling_are_left_out(session: AsyncSession) -> None:
    events = Events(session)
    for week in range(0, 9):
        await events.add(
            title=f"FIXTURE: Storm {week}",
            category="weather",
            subcategory="tropical-cyclone",
            country_code="PL",
            occurred_at=END - WEEK * week - timedelta(days=1),
        )
    # Only the latest three weeks were polled: too little history.
    await events.polled("fixture-risk-feed", END - WEEK * 3, END)

    risk = await country_risk(session, "PL", window_days=7, now=FIXTURE_NOW)
    (storms,) = risk.categories
    assert storms.activity.state == "insufficient_history"
    assert storms.activity.baseline == [1, 1]
    assert storms.activity.usual is None and storms.activity.ratio is None


async def test_a_source_first_polled_this_hour_was_not_watching_before(
    session: AsyncSession,
) -> None:
    # A new source can list events that began long ago (GDACS droughts and fires do).
    events = Events(session)
    for age in (timedelta(days=300), timedelta(days=2), timedelta(days=1)):
        await events.add(
            title=f"FIXTURE: Fire {age.days}",
            category="natural-disaster",
            subcategory="wildfire",
            country_code="UA",
            occurred_at=END - age,
        )
    await events.polled("fixture-risk-feed", END + timedelta(minutes=1), END + timedelta(minutes=2))

    overview = await risk_overview(session, window_days=7, now=END + timedelta(minutes=5))

    assert overview.above_usual == []
    assert overview.states == {"incomplete_coverage": 1}


async def test_overview_lists_pairs_above_their_usual_range(
    session: AsyncSession, world: Events
) -> None:
    overview = await risk_overview(session, window_days=7, now=FIXTURE_NOW)
    # Brazil has events only in the current week: its earlier weeks were polled with
    # nothing found, so they count as zeros and two floods are above that (larger ratio).
    assert [(i.country.code, i.category) for i in overview.above_usual] == [
        ("BR", "natural-disaster"),
        ("UA", "natural-disaster"),
    ]
    assert overview.states == {"above_usual": 2}


async def test_database_series_start_when_the_source_started(
    session: AsyncSession, world: Events
) -> None:
    series = await database_series(session, window_days=7, windows=12, now=FIXTURE_NOW)
    # The source's first event was in week 8, part way through that window, so UA's
    # series starts with week 7.
    assert [1] * 7 + [6] in series


async def test_risk_api(
    session: AsyncSession, world: Events, db_api_client: httpx2.AsyncClient
) -> None:
    response = await db_api_client.get("/api/v1/risk/countries/UA", params={"window_days": 30})
    assert response.status_code == 200
    body = response.json()["data"]
    assert body["method_version"] == "risk-v1"
    assert body["window"]["days"] == 30
    assert body["dependencies"]["status"] == "unavailable"

    assert (await db_api_client.get("/api/v1/risk/countries/ZZ")).status_code == 404
    bad = await db_api_client.get("/api/v1/risk/countries/UA", params={"window_days": 14})
    assert bad.status_code == 422
    overview = await db_api_client.get("/api/v1/risk/overview", params={"window_days": 7})
    assert overview.status_code == 200
    assert "above_usual" in overview.json()["data"]
