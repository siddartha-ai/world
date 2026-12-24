"""Public REST API (ADR-0034): domain feeds, event sources, countries, the event
stream, API keys, rate limits and usage counters, against real PostGIS and Redis.
Every row is a labelled fixture."""

import json
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx2
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import api_client
from tests.integration.db.factories import make_event, make_record, make_source
from worldnexus.api import access
from worldnexus.api.dependencies import get_db_session, get_db_session_factory
from worldnexus.core.settings import Settings
from worldnexus.main import create_app
from worldnexus.modules.events.models import Event, EventCategory, SeverityLevel
from worldnexus.modules.events.repository import CategoryRepository
from worldnexus.modules.identity import create_api_key, revoke_api_key

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

T0 = datetime(2026, 4, 1, tzinfo=UTC)
ADMIN_TOKEN = secrets.token_hex(32)  # generated per run, never a real credential


async def _category(session: AsyncSession, slug: str) -> EventCategory:
    category = await CategoryRepository(session).get_by_slug(slug)
    assert category is not None
    return category


async def _seed(session: AsyncSession) -> dict[str, Event]:
    seismic = await make_source(
        session, slug="fixture-seismic", name="Fixture seismic network", source_type="primary"
    )
    forecasts = await make_source(
        session, slug="fixture-forecast", name="Fixture forecasts", source_type="primary"
    )
    wire = await make_source(
        session, slug="fixture-news", name="Fixture news aggregator", source_type="aggregator"
    )
    disaster = await _category(session, "natural-disaster")
    earthquake = await _category(session, "earthquake")
    weather = await _category(session, "weather")
    geopolitics = await _category(session, "geopolitics")
    events = {
        "big_quake": await make_event(
            session,
            category=disaster,
            subcategory_id=earthquake.id,
            title="Fixture M6.1 earthquake",
            occurred_at=T0,
            lat=35.0,
            lon=139.0,
            record=await make_record(session, seismic),
            severity_level=SeverityLevel.SEVERE,
            severity_native=Decimal("6.1"),
            severity_unit="mww",
            attributes={
                "magnitude": 6.1,
                "magnitude_type": "mww",
                "depth_km": 10.5,
                "review_status": "reviewed",
                "tsunami_flag": True,
                "felt_reports": 12,
                "pager_alert": "yellow",
                "mmi": "not a number",
                "cdi": 4.2,
            },
        ),
        "small_quake": await make_event(
            session,
            category=disaster,
            subcategory_id=earthquake.id,
            title="Fixture M2.6 earthquake",
            occurred_at=T0 + timedelta(hours=1),
            record=await make_record(session, seismic),
            severity_native=Decimal("2.6"),
            severity_unit="ml",
            attributes={"magnitude": 2.6},
        ),
        "storm": await make_event(
            session,
            category=weather,
            title="Forecast: fixture heavy rain",
            occurred_at=T0,
            record=await make_record(session, forecasts),
            attributes={
                "forecast": True,
                "wmo_weather_code": 65,
                "precipitation_sum": {"value": 42.5, "unit": "mm"},
                "Bad Key": {"value": 1, "unit": "x"},
                "temperature_2m_max": {"value": "warm", "unit": "°C"},
            },
        ),
        "protest": await make_event(
            session,
            category=geopolitics,
            title="Fixture protest reported by news",
            occurred_at=T0,
            record=await make_record(session, wire),
        ),
    }
    return events


async def test_earthquakes_carry_network_values_and_filter_by_magnitude(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    await _seed(session)
    response = await db_api_client.get(
        "/api/v1/earthquakes", params={"start": T0.isoformat(), "sort": "oldest"}
    )
    assert response.status_code == 200
    body = response.json()["data"]
    assert [i["title"] for i in body["items"]] == [
        "Fixture M6.1 earthquake",
        "Fixture M2.6 earthquake",
    ]
    quake = body["items"][0]["earthquake"]
    assert quake["magnitude"] == 6.1
    assert quake["depth_km"] == 10.5
    assert quake["tsunami_flag"] is True
    assert quake["pager_alert"] == "yellow"
    assert quake["mmi"] is None  # a non-number from the source becomes null
    assert [s["slug"] for s in body["sources"]] == ["fixture-seismic"]
    assert body["sources"][0]["source_type"] == "primary"

    strong = await db_api_client.get(
        "/api/v1/earthquakes", params={"start": T0.isoformat(), "min_magnitude": "5"}
    )
    assert [i["title"] for i in strong.json()["data"]["items"]] == ["Fixture M6.1 earthquake"]
    assert (
        await db_api_client.get("/api/v1/earthquakes", params={"min_magnitude": "11"})
    ).status_code == 422


async def test_event_detail_carries_network_values_for_measured_earthquakes_only(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    events = await _seed(session)

    async def details(name: str) -> dict[str, Any] | None:
        response = await db_api_client.get(f"/api/v1/events/{events[name].id}")
        assert response.status_code == 200
        found: dict[str, Any] | None = response.json()["data"]["earthquake"]
        return found

    big = await details("big_quake")
    assert big is not None
    assert (big["depth_km"], big["felt_reports"], big["cdi"], big["mmi"]) == (10.5, 12, 4.2, None)
    small = await details("small_quake")
    assert small is not None and small["depth_km"] is None
    assert await details("storm") is None


async def test_weather_marks_forecasts_and_keeps_valid_values_only(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    await _seed(session)
    response = await db_api_client.get("/api/v1/weather", params={"start": T0.isoformat()})
    [item] = response.json()["data"]["items"]
    assert item["weather"] == {
        "forecast": True,
        "wmo_weather_code": 65,
        "variables": {"precipitation_sum": {"value": 42.5, "unit": "mm"}},
    }


async def test_news_lists_only_news_and_aggregator_sources(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    await _seed(session)
    response = await db_api_client.get("/api/v1/news", params={"start": T0.isoformat()})
    body = response.json()["data"]
    assert [i["title"] for i in body["items"]] == ["Fixture protest reported by news"]
    assert "fixture-news" in [s["slug"] for s in body["sources"]]
    assert "fixture-seismic" not in [s["slug"] for s in body["sources"]]
    assert "no article text" in body["note"]
    # Asking for a non-news source through /news finds nothing.
    other = await db_api_client.get(
        "/api/v1/news", params={"start": T0.isoformat(), "source": "fixture-seismic"}
    )
    assert other.json()["data"]["items"] == []


async def test_event_sources_lists_records_and_attribution(
    session: AsyncSession, db_api_client: httpx2.AsyncClient
) -> None:
    events = await _seed(session)
    event_id = events["big_quake"].id
    response = await db_api_client.get(f"/api/v1/events/{event_id}/sources")
    assert response.status_code == 200
    body = response.json()["data"]
    assert body["event_id"] == str(event_id)
    [record] = body["source_records"]
    assert record["role"] == "origin"
    assert [s["slug"] for s in body["sources"]] == ["fixture-seismic"]
    assert body["sources"][0]["attribution"].startswith("fixture")
    missing = await db_api_client.get("/api/v1/events/01900000-0000-7000-8000-000000000000/sources")
    assert missing.status_code == 404


@pytest.mark.parametrize(("code", "status"), [("in", 200), ("IND", 200), ("ZZ", 404), ("1", 422)])
async def test_country_by_code(db_api_client: httpx2.AsyncClient, code: str, status: int) -> None:
    response = await db_api_client.get(f"/api/v1/countries/{code}")
    assert response.status_code == status
    if status == 200:
        assert response.json()["data"]["code"] == "IN"


def _stream_app(session: AsyncSession, **settings: object) -> httpx2.AsyncClient:
    app = create_app(Settings(**settings))  # type: ignore[arg-type]

    async def _session() -> AsyncIterator[AsyncSession]:
        yield session

    @asynccontextmanager
    async def _shared() -> AsyncIterator[AsyncSession]:
        yield session  # the test's rolled-back session; never closed here

    app.dependency_overrides[get_db_session] = _session
    app.dependency_overrides[get_db_session_factory] = lambda: _shared
    return app  # type: ignore[return-value]


def _messages(text: str) -> list[dict[str, str]]:
    messages = []
    for block in text.split("\n\n"):
        fields: dict[str, str] = {}
        for line in block.splitlines():
            if line.startswith(":") or ":" not in line:
                continue
            name, _, value = line.partition(":")
            fields[name] = value.strip()
        if fields.get("event") == "event":
            messages.append(fields)
    return messages


async def test_stream_sends_recent_events_and_resumes_after_last_event_id(
    session: AsyncSession,
) -> None:
    now = datetime.now(UTC)
    disaster = await _category(session, "natural-disaster")
    source = await make_source(session, slug="fixture-stream", name="Fixture stream feed")
    first = await make_event(
        session,
        category=disaster,
        title="Fixture streamed event one",
        record=await make_record(session, source),
        first_seen_at=now - timedelta(minutes=30),
    )
    await make_event(
        session,
        category=disaster,
        title="Fixture streamed event two",
        record=await make_record(session, source),
        first_seen_at=now - timedelta(minutes=20),
    )
    app = _stream_app(session, stream_poll_seconds=0.05, stream_max_seconds=0.3)
    async with api_client(app) as client:  # type: ignore[arg-type]
        response = await client.get(
            "/api/v1/stream/events",
            params={
                "since": (now - timedelta(hours=1)).isoformat(),
                "category": "natural-disaster",
            },
        )
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        messages = _messages(response.text)
        titles = [json.loads(m["data"])["title"] for m in messages]
        assert titles[:2] == ["Fixture streamed event one", "Fixture streamed event two"]
        assert json.loads(messages[0]["data"])["id"] == str(first.id)

        resumed = await client.get(
            "/api/v1/stream/events",
            params={"source": "fixture-stream"},
            headers={"Last-Event-ID": messages[0]["id"]},
        )
        resumed_titles = [json.loads(m["data"])["title"] for m in _messages(resumed.text)]
        # At-least-once: the late window may resend event one; event two must arrive.
        assert "Fixture streamed event two" in resumed_titles

        assert (
            await client.get("/api/v1/stream/events", headers={"Last-Event-ID": "garbage"})
        ).status_code == 422
        too_old = (now - timedelta(days=2)).isoformat()
        assert (
            await client.get("/api/v1/stream/events", params={"since": too_old})
        ).status_code == 422


async def test_stream_refuses_when_disabled(session: AsyncSession) -> None:
    app = _stream_app(session, stream_max_connections=0)
    async with api_client(app) as client:  # type: ignore[arg-type]
        response = await client.get("/api/v1/stream/events")
    assert response.status_code == 503
    assert response.json()["code"] == "stream_busy"


class _FrozenClock:
    """A fixed, random minute, so rate-limit counters start empty and no minute
    boundary falls between a test's requests."""

    moment = datetime(2001, 1, 1, tzinfo=UTC) + timedelta(minutes=secrets.randbelow(10**6))

    @classmethod
    def now(cls, tz: object = None) -> datetime:
        return cls.moment


async def test_anonymous_clients_are_rate_limited_per_ip(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(access, "datetime", _FrozenClock)
    monkeypatch.setenv("PUBLIC_API_RATE_LIMIT_PER_MINUTE", "3")
    app = _stream_app(session)
    async with api_client(app) as client:  # type: ignore[arg-type]
        first = await client.get("/api/v1/countries/IN")
        second = await client.get("/api/v1/countries/IN")
        export = await client.get("/api/v1/events/export")  # a streamed response
        fourth = await client.get("/api/v1/countries/IN")
        health = await client.get("/api/v1/health")
    assert first.status_code == second.status_code == export.status_code == 200
    assert first.headers["RateLimit-Limit"] == "3"
    assert first.headers["RateLimit-Remaining"] == "2"
    assert second.headers["RateLimit-Remaining"] == "1"
    assert export.headers["RateLimit-Remaining"] == "0"
    assert fourth.status_code == 429
    assert fourth.json()["code"] == "rate_limited"
    assert fourth.headers["Retry-After"] == fourth.headers["RateLimit-Reset"]
    assert health.status_code == 200  # health is never limited
    assert "RateLimit-Limit" not in health.headers


async def test_made_up_api_keys_count_against_the_ip_limit(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """WN-SEC-02 (security audit 2026-12): a 401 for an invalid key used to skip the
    rate limiter, so rotating made-up keys bypassed the anonymous limit."""

    class OtherMinute(_FrozenClock):  # a minute no other test counts in
        moment = _FrozenClock.moment + timedelta(days=1000)

    monkeypatch.setattr(access, "datetime", OtherMinute)
    monkeypatch.setenv("PUBLIC_API_RATE_LIMIT_PER_MINUTE", "3")
    app = _stream_app(session)
    async with api_client(app) as client:  # type: ignore[arg-type]
        answers = [
            await client.get(
                "/api/v1/countries", headers={"X-API-Key": f"wnx_guess{n:05d}_" + "x" * 40}
            )
            for n in range(4)
        ]
        anonymous = await client.get("/api/v1/countries")
    assert [a.status_code for a in answers] == [401, 401, 401, 429]
    assert answers[3].headers["Retry-After"]
    assert anonymous.status_code == 429  # the guesses used up this IP's budget


async def test_api_keys_get_their_own_limit_and_usage_report(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(access, "datetime", _FrozenClock)
    monkeypatch.setenv("API_KEY_RATE_LIMIT_PER_MINUTE", "100")
    monkeypatch.setenv("ADMIN_API_TOKEN", ADMIN_TOKEN)
    info, key = await create_api_key(session, "fixture integration key", rate_limit_per_minute=5)
    _, revoked = await create_api_key(session, "fixture revoked key")
    await revoke_api_key(session, revoked.split("_")[1])
    app = _stream_app(session)
    async with api_client(app) as client:  # type: ignore[arg-type]
        ok = await client.get("/api/v1/countries", headers={"X-API-Key": key})
        assert ok.status_code == 200
        assert ok.headers["RateLimit-Limit"] == "5"  # the key's own limit

        for bad in [revoked, "wnx_nosuchkey_" + "x" * 40, "not-a-key"]:
            response = await client.get("/api/v1/countries", headers={"X-API-Key": bad})
            assert response.status_code == 401
            assert response.json()["code"] == "invalid_api_key"

        assert (await client.get("/api/v1/admin/usage")).status_code == 401
        usage = await client.get(
            "/api/v1/admin/usage",
            params={"days": 1},
            headers={"Authorization": f"Bearer {ADMIN_TOKEN}"},
        )
    assert usage.status_code == 200
    [today] = usage.json()["data"]
    [mine] = [c for c in today["clients"] if c["client"] == f"key:{info.prefix}"]
    assert mine["name"] == "fixture integration key"
    assert mine["requests"] == 1
    assert any(r["route"] == "GET /api/v1/countries" for r in today["routes"])
    assert today["by_status"].get("401", 0) >= 3
    assert "127.0.0.1" not in usage.text  # no IP addresses are kept


async def test_every_read_endpoint_answers_with_the_envelope(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One request to each GET endpoint of the public API (stream and admin included)."""
    monkeypatch.setenv("ADMIN_API_TOKEN", ADMIN_TOKEN)
    events = await _seed(session)
    event_id = events["big_quake"].id
    window = {"start": T0.isoformat(), "end": (T0 + timedelta(days=1)).isoformat()}
    paths: list[tuple[str, dict[str, str]]] = [
        ("/api/v1/providers", {}),
        ("/api/v1/countries", {}),
        ("/api/v1/countries/activity", {}),
        ("/api/v1/countries/IN", {}),
        ("/api/v1/countries/IN/profile", {}),
        ("/api/v1/events", {}),
        ("/api/v1/events/points", {}),
        ("/api/v1/events/categories", {}),
        ("/api/v1/events/timeline", window),
        (f"/api/v1/events/{event_id}", {}),
        (f"/api/v1/events/{event_id}/sources", {}),
        ("/api/v1/earthquakes", {}),
        ("/api/v1/weather", {}),
        ("/api/v1/news", {}),
        (f"/api/v1/analysis/events/{event_id}/evidence", {}),
        (f"/api/v1/analysis/events/{event_id}/correlations", {}),
        ("/api/v1/analysis/impact-graph/seeds", {}),
        ("/api/v1/analysis/impact-graph/node", {"id": f"event:{event_id}"}),
        ("/api/v1/scenarios", {}),
        ("/api/v1/scenarios/models", {}),
        ("/api/v1/admin/pipeline", {}),
        ("/api/v1/admin/pipeline/jobs", {}),
        ("/api/v1/admin/usage", {}),
    ]
    app = _stream_app(session, stream_poll_seconds=0.05, stream_max_seconds=0.1)
    admin = {"Authorization": f"Bearer {ADMIN_TOKEN}"}
    async with api_client(app) as client:  # type: ignore[arg-type]
        for path, params in paths:
            response = await client.get(path, params=params, headers=admin)
            assert response.status_code == 200, (path, response.text[:300])
            body = response.json()
            assert set(body) == {"data", "meta"}, path
            assert body["meta"]["request_id"] == response.headers["X-Request-ID"]
        export = await client.get("/api/v1/events/export", params=window)
        assert export.status_code == 200
        assert export.text.startswith("id,title,")
        stream = await client.get("/api/v1/stream/events")
        assert stream.status_code == 200
        assert stream.text.startswith("retry:")
