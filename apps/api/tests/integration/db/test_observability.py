"""Observability (ADR-0037): Prometheus metrics and worker health on real PostGIS and Redis."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx2
import pytest
from pydantic import SecretStr
from redis.asyncio import Redis

from tests.conftest import api_client
from worldnexus.api.usage import _key as usage_key
from worldnexus.core.redis import create_redis_client
from worldnexus.core.settings import Settings
from worldnexus.main import create_app
from worldnexus.modules.sources import RedisHealthStore
from worldnexus.workers import heartbeat as heartbeat_module
from worldnexus.workers.heartbeat import MONITORED_QUEUES, heartbeat_key

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

ADMIN = "fixture-admin-token-" + "x" * 20
METRICS_TOKEN = "fixture-metrics-token-" + "y" * 20


@pytest.fixture
def settings(migrated_database_url: str) -> Settings:
    return Settings().model_copy(update={"database_url": migrated_database_url})


@pytest.fixture
async def redis() -> AsyncIterator[Redis]:
    client = create_redis_client(Settings())
    keys = [heartbeat_key(q) for q in MONITORED_QUEUES]
    await client.delete(*keys)
    yield client
    await client.delete(*keys)
    await client.aclose()


async def _metrics(settings: Settings, **headers: str) -> httpx2.Response:
    async with api_client(create_app(settings)) as client:
        await client.get("/api/v1/health")
        await client.get("/api/v1/events")
        return await client.get("/metrics", headers=headers)


def _lines(body: str, name: str) -> list[str]:
    return [line for line in body.splitlines() if line.startswith(name)]


async def test_metrics_report_requests_providers_pool_and_sources(
    settings: Settings, redis: Redis
) -> None:
    at = datetime.now(UTC) - timedelta(minutes=2)
    await RedisHealthStore(redis).record_success("usgs-earthquakes", at)
    try:
        response = await _metrics(settings)
    finally:
        await redis.delete(RedisHealthStore._key("usgs-earthquakes"))

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    body = response.text
    assert _lines(
        body, 'worldnexus_http_requests_total{method="GET",route="/api/v1/events",status="200"}'
    )
    assert _lines(body, "worldnexus_http_request_duration_seconds_bucket")
    assert 'worldnexus_metrics_source_up{source="database"} 1.0' in body
    assert 'worldnexus_metrics_source_up{source="redis"} 1.0' in body
    assert _lines(body, 'worldnexus_db_pool_connections{state="size"}')
    statuses = _lines(body, 'worldnexus_provider_status{provider="usgs-earthquakes"')
    assert len(statuses) == 1  # one current status per provider
    assert _lines(body, 'worldnexus_provider_status{provider="gdelt-events",status="disabled"}')
    last = _lines(body, 'worldnexus_provider_last_success_timestamp_seconds{provider="usgs')
    assert last and abs(float(last[0].split()[-1]) - at.timestamp()) < 1
    # No query strings, IP addresses or secrets in labels.
    assert "?" not in body and "127.0.0.1" not in body


async def test_worker_heartbeats_reach_metrics_and_the_admin_api(
    settings: Settings, redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(heartbeat_module, "get_settings", Settings)
    heartbeat_module.heartbeat("ingest")
    heartbeat_module.heartbeat("not-a-queue")  # ignored
    with_admin = settings.model_copy(update={"admin_api_token": SecretStr(ADMIN)})

    body = (await _metrics(with_admin)).text
    [age] = _lines(body, 'worldnexus_worker_heartbeat_age_seconds{queue="ingest"}')
    assert 0 <= float(age.split()[-1]) < 60
    assert not _lines(body, 'worldnexus_worker_heartbeat_age_seconds{queue="analysis"}')

    async with api_client(create_app(with_admin)) as client:
        denied = await client.get("/api/v1/admin/workers")
        response = await client.get(
            "/api/v1/admin/workers", headers={"Authorization": f"Bearer {ADMIN}"}
        )
    assert denied.status_code == 401
    data = response.json()["data"]
    assert data["status"] == "degraded"
    queues = {q["queue"]: q["status"] for q in data["queues"]}
    assert queues == {"ingest": "ok", "default": "missing", "analysis": "missing"}
    assert isinstance(data["ingestion_runs_last_24h"], list)


async def test_metrics_token_and_switch(settings: Settings) -> None:
    protected = settings.model_copy(update={"metrics_token": SecretStr(METRICS_TOKEN)})
    assert (await _metrics(protected)).status_code == 401
    wrong = await _metrics(protected, Authorization="Bearer " + "z" * 40)
    assert wrong.status_code == 401
    ok = await _metrics(protected, Authorization=f"Bearer {METRICS_TOKEN}")
    assert ok.status_code == 200

    off = settings.model_copy(update={"metrics_enabled": False})
    assert (await _metrics(off)).status_code == 404


async def test_metrics_stay_up_when_the_database_is_down() -> None:
    broken = Settings().model_copy(
        update={"database_url": "postgresql+psycopg://placeholder:placeholder@127.0.0.1:1/none"}
    )
    response = await _metrics(broken)
    assert response.status_code == 200
    assert 'worldnexus_metrics_source_up{source="database"} 0.0' in response.text
    assert "placeholder" not in response.text
    # The failed data request is counted as a 503.
    assert _lines(
        response.text,
        'worldnexus_http_requests_total{method="GET",route="/api/v1/events",status="503"}',
    )


async def test_metrics_scrapes_are_not_public_api_usage(settings: Settings, redis: Redis) -> None:
    async with api_client(create_app(settings)) as client:
        await client.get("/metrics")
    fields = await redis.hkeys(usage_key(datetime.now(UTC).date()))
    assert not any(b"/metrics" in field for field in fields)
