"""The intelligence briefing on real PostGIS, with SYNTHETIC reports (ADR-0010)."""

from datetime import timedelta

import httpx2
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.fixtures.synthetic_reports import FIXTURE_NOW, OCCURRED
from tests.integration.db.factories import make_event, make_record, make_source
from tests.integration.db.test_events_api import _category
from worldnexus.modules.analysis.briefing import briefing
from worldnexus.modules.analysis.models import EventSummary, Producer
from worldnexus.modules.analysis.repository import EventSummaryRepository
from worldnexus.modules.events import EventFilters
from worldnexus.modules.events.models import (
    Event,
    EventCluster,
    EventClusterMember,
    EventStatus,
    SeverityLevel,
)
from worldnexus.plugins import BriefingToolInput, Finding, GuardedTool

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

PATH = "/api/v1/analysis/briefing"
WINDOW = {
    "start": (FIXTURE_NOW - timedelta(days=1)).isoformat(),
    "end": FIXTURE_NOW.isoformat(),
}


async def _group(session: AsyncSession, events: list[Event]) -> None:
    cluster = EventCluster(
        category_id=events[0].category_id,
        representative_event_id=events[0].id,
        report_count=len(events),
        first_occurred_at=OCCURRED,
        first_seen_at=OCCURRED,
        last_seen_at=FIXTURE_NOW,
    )
    session.add(cluster)
    await session.flush()
    session.add_all(EventClusterMember(cluster_id=cluster.id, event_id=e.id) for e in events)
    await session.flush()


async def _seed(session: AsyncSession) -> dict[str, Event]:
    source = await make_source(session, slug="fixture-feed", name="Fixture feed")
    politics = await _category(session, "geopolitics")
    disaster = await _category(session, "natural-disaster")

    async def add(title: str, *, hours: float = 0, **values: object) -> Event:
        values.setdefault("category", politics)
        return await make_event(
            session,
            title=f"FIXTURE: {title}",
            occurred_at=OCCURRED - timedelta(hours=hours),
            record=await make_record(session, source),
            **values,  # type: ignore[arg-type]
        )

    events = {
        "newest": await add("newest, severity unknown"),
        "talks": await add("talks", hours=5),
        "talks_again": await add("talks, second report", hours=6),
        "minor": await add("minor flood", hours=2, severity_level=SeverityLevel.MINOR),
        "severe": await add(
            "severe quake", hours=8, severity_level=SeverityLevel.SEVERE, category=disaster
        ),
        "retracted": await add(
            "retracted", severity_level=SeverityLevel.EXTREME, status=EventStatus.RETRACTED
        ),
        "old": await add("last week", hours=200, severity_level=SeverityLevel.EXTREME),
    }
    await _group(session, [events["talks"], events["talks_again"]])
    return events


async def test_orders_by_severity_then_reports_then_time_one_per_group(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    events = await _seed(session)
    response = await db_api_client.get(PATH, params=WINDOW)

    assert response.status_code == 200
    data = response.json()["data"]
    assert [e["event_id"] for e in data["events"]] == [
        str(events[k].id) for k in ("severe", "minor", "talks", "newest")
    ]
    assert [e["reason"] for e in data["events"]] == [
        "Severity severe, 1 report",
        "Severity minor, 1 report",
        "Severity unknown, 2 reports",
        "Severity unknown, 1 report",
    ]
    assert data["total_events"] == 5
    assert data["overview"][1] == "Most events: Geopolitics (4), Natural disasters (1)."
    assert data["method"] and data["limitations"]


async def test_every_event_cites_its_source_and_its_stored_summary(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    events = await _seed(session)
    repository = EventSummaryRepository(session)
    for text in ("FIXTURE: replaced summary.", "FIXTURE: current summary."):
        await repository.add_current(
            EventSummary(
                event_id=events["severe"].id,
                language="en",
                summary_text=text,
                producer=Producer.RULE,
                model_name="worldnexus-rules",
                prompt_version="s1",
                generated_at=FIXTURE_NOW,
            )
        )
    data = (await db_api_client.get(PATH, params=WINDOW)).json()["data"]

    severe, minor = data["events"][:2]
    assert severe["summary"]["text"] == "FIXTURE: current summary."
    assert severe["summary"]["producer"] == "rule"
    assert minor["summary"] is None
    for event in data["events"]:
        assert [s["source_name"] for s in event["sources"]] == ["Fixture feed"]


async def test_filters_and_limit(session: AsyncSession, db_api_client: httpx2.AsyncClient) -> None:
    events = await _seed(session)
    politics = await db_api_client.get(
        PATH, params={**WINDOW, "category": "geopolitics", "limit": 1}
    )
    assert [e["event_id"] for e in politics.json()["data"]["events"]] == [str(events["minor"].id)]
    severe = await db_api_client.get(PATH, params={**WINDOW, "severity": "severe"})
    assert severe.json()["data"]["total_events"] == 1

    empty = (await db_api_client.get(PATH, params={**WINDOW, "category": "energy"})).json()["data"]
    assert empty["events"] == []
    assert empty["overview"][0].startswith("No stored event matches")

    for bad in ({"bbox": "1,2"}, {"category": "nope"}, {"limit": 0}):
        assert (await db_api_client.get(PATH, params={**WINDOW, **bad})).status_code == 422


async def test_plugin_tools_see_more_events_than_the_list_shows(session: AsyncSession) -> None:
    events = await _seed(session)

    class Counter:
        name, version, title = "fixture-counter", "1", "FIXTURE counter"

        def analyze(self, briefing: BriefingToolInput) -> list[Finding]:
            ids = tuple(e.id for e in briefing.events)
            names = {n for e in briefing.events for n in e.source_names}
            return [Finding(text=f"{len(ids)} from {', '.join(sorted(names))}", event_ids=ids)]

    result = await briefing(
        session,
        EventFilters(start=FIXTURE_NOW - timedelta(days=1), end=FIXTURE_NOW),
        limit=1,
        now=FIXTURE_NOW,
        tools=(GuardedTool("fixture-plugin", "1.0.0", Counter()),),
    )
    assert [e.event_id for e in result.events] == [events["severe"].id]
    (finding,) = result.findings
    assert (finding.plugin, finding.text) == ("fixture-plugin", "4 from Fixture feed")
