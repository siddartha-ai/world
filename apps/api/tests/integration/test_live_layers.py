"""Live layers through the real Redis: polling, expiry and the API."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx2
import pytest
from redis.asyncio import Redis

from tests.conftest import api_client
from tests.unit.live_layers.test_connectors import recorded
from worldnexus.core.redis import create_redis_client
from worldnexus.core.settings import Settings
from worldnexus.main import create_app
from worldnexus.modules.live import service, store

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
async def redis(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Redis]:
    # Its own keys, so a development stack on the same Redis keeps its snapshots.
    monkeypatch.setattr(store, "_PREFIX", "worldnexus:test-live")
    # The request budget is shared through Redis too; several polls a minute are fine here.
    monkeypatch.setenv("PROVIDER_NOAA_AURORA_RATE_LIMITS", "1000/60")
    for slug in ("NASA_ISS", "NOAA_AURORA", "OPEN_METEO_CURRENT"):
        monkeypatch.setenv(f"PROVIDER_{slug}_ENABLED", "false")
    client = create_redis_client(settings)
    try:
        yield client
    finally:
        async for key in client.scan_iter(match="worldnexus:test-live:*"):
            await client.delete(key)
        await client.aclose()


def answer(slug: str) -> httpx2.MockTransport:
    return httpx2.MockTransport(lambda _: httpx2.Response(200, content=recorded(slug)))


async def test_a_layer_says_whether_it_is_off_waiting_or_available(
    settings: Settings, redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with api_client(create_app(settings)) as client:

        async def aurora() -> dict[str, object]:
            response = await client.get("/api/v1/live/aurora")
            assert response.status_code == 200
            data: dict[str, object] = response.json()["data"]
            return data

        off = await aurora()
        assert (off["status"], off["aurora"]) == ("disabled", None)

        monkeypatch.setenv("PROVIDER_NOAA_AURORA_ENABLED", "true")
        waiting = await aurora()
        assert (waiting["status"], waiting["aurora"]) == ("waiting", None)

        outcome = await service.refresh_layer(
            service.AURORA, settings=settings, redis=redis, transport=answer("noaa-aurora")
        )
        assert outcome == "refreshed"
        available = await aurora()
        assert available["status"] == "available"
        assert available["fetched_at"] is not None
        assert isinstance(available["aurora"], dict)
        assert len(available["aurora"]["values"]) == 360 * 181
        credit = available["credit"]
        assert isinstance(credit, dict)
        assert "NOAA" in credit["text"]


async def test_station_track_surrounds_now_and_ends_with_the_trajectory(
    settings: Settings, redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_NASA_ISS_ENABLED", "true")
    now = datetime(2026, 12, 23, 18, 0, 30, tzinfo=UTC)
    await service.refresh_layer(
        service.STATION,
        settings=settings,
        redis=redis,
        transport=answer("nasa-iss"),
        now=lambda: now,
    )
    layer = await service.station_layer(settings, redis, now)
    assert layer.station is not None
    points = layer.station.points
    assert points[0].at == now.replace(second=0) - service.TRACK_PAST
    assert points[-1].at == now.replace(second=0) + service.TRACK_FUTURE
    assert len(points) == 140
    assert max(abs(point.lat) for point in points) == pytest.approx(51.8, abs=0.3)

    later = await service.station_layer(settings, redis, now + timedelta(days=5))
    assert (later.status.value, later.station) == ("waiting", None)


async def test_due_layers_are_polled_once_per_interval_and_sooner_after_a_failure(
    settings: Settings, redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    results = {"nasa-iss": "refreshed", "noaa-aurora": "failed: timeout"}

    async def refresh(layer: service.LiveLayer, **_: object) -> str:
        slug = layer.provider.metadata.slug
        calls.append(slug)
        return results[slug]

    monkeypatch.setattr(service, "refresh_layer", refresh)
    monkeypatch.setenv("PROVIDER_NASA_ISS_ENABLED", "true")
    monkeypatch.setenv("PROVIDER_NOAA_AURORA_ENABLED", "true")

    assert await service.refresh_due_layers(settings=settings, redis=redis) == results
    assert await service.refresh_due_layers(settings=settings, redis=redis) == {}
    assert sorted(calls) == ["nasa-iss", "noaa-aurora"]  # the disabled one is never polled
    assert await redis.ttl("worldnexus:test-live:polled:nasa-iss") > 3_600
    assert await redis.ttl("worldnexus:test-live:polled:noaa-aurora") <= service.RETRY_SECONDS


async def test_a_failed_poll_keeps_the_last_snapshot(
    settings: Settings, redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_NOAA_AURORA_ENABLED", "true")

    async def poll(transport: httpx2.MockTransport) -> str:
        return await service.refresh_layer(
            service.AURORA, settings=settings, redis=redis, transport=transport
        )

    assert await poll(answer("noaa-aurora")) == "refreshed"
    before = await service.aurora_layer(settings, redis)
    gone = httpx2.MockTransport(lambda _: httpx2.Response(404))
    assert (await poll(gone)).startswith("failed")
    assert await service.aurora_layer(settings, redis) == before
