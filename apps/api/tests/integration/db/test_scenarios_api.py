"""Scenario Lab API (ADR-0032): models, stateless runs, saving, reloading with a
reproducibility check, listing, validation and the save rate limit."""

import uuid
from collections.abc import AsyncIterator

import httpx2
import pytest
from redis.asyncio import Redis
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import api_client
from worldnexus.api.dependencies import get_db_session
from worldnexus.core.settings import Settings
from worldnexus.main import create_app
from worldnexus.modules.scenarios.models import Scenario

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
async def limited_client(session: AsyncSession) -> AsyncIterator[httpx2.AsyncClient]:
    settings = Settings().model_copy(update={"scenario_rate_limit_per_minute": 2})
    redis = Redis.from_url(str(settings.redis_url))
    async for key in redis.scan_iter("worldnexus:scenarios:rate:*"):
        await redis.delete(key)
    await redis.aclose()
    app = create_app(settings)

    async def _test_session() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_db_session] = _test_session
    async with api_client(app) as client:
        yield client


def _request(**extra: object) -> dict[str, object]:
    return {
        "model_key": "oil_price_shock",
        "horizon": 6,
        "inputs": {"shock_pct": {"value": 50, "low": 30, "high": 80}},
        "country_codes": ["de", "FR"],
        "industry": "manufacturing",
        **extra,
    }


async def test_lists_the_five_models(db_api_client: httpx2.AsyncClient) -> None:
    response = await db_api_client.get("/api/v1/scenarios/models")
    assert response.status_code == 200
    catalog = response.json()["data"]
    assert "manufacturing" in catalog["industries"]
    models = catalog["models"]
    assert [m["key"] for m in models] == [
        "oil_price_shock",
        "shipping_disruption",
        "electricity_price_increase",
        "industrial_disaster",
        "trade_restriction",
    ]
    oil = models[0]
    assert oil["version"] == 1
    assert oil["assumptions"] and oil["formulas"]
    shock = next(p for p in oil["parameters"] if p["key"] == "shock_pct")
    assert (shock["minimum"], shock["maximum"], shock["worse_when"]) == (-80, 300, "higher")


async def test_run_is_hypothetical_deterministic_and_not_stored(
    db_api_client: httpx2.AsyncClient,
) -> None:
    first = await db_api_client.post("/api/v1/scenarios/run", json=_request())
    second = await db_api_client.post("/api/v1/scenarios/run", json=_request())
    assert first.status_code == 200
    run = first.json()["data"]
    assert run["hypothetical"] is True
    assert "not a forecast" in run["disclaimer"]
    assert run["countries"] == [
        {"code": "DE", "name": "Germany"},
        {"code": "FR", "name": "France"},
    ]
    assert run["industry"] == "manufacturing"
    assert set(run["inputs"]) == {
        "shock_pct",
        "ramp_months",
        "retention_pct",
        "fuel_pass_through_pct",
        "energy_cost_share_pct",
        "fuel_cpi_weight_pct",
    }
    results = run["results"]
    assert results["periods"] == list(range(7))
    assert [c["case"] for c in results["cases"]] == ["best", "base", "worst"]
    base = results["cases"][1]
    assert base["series"]["crude_price_pct"][:2] == [0, 50]
    assert results["sensitivity"][0]["swing"] >= results["sensitivity"][-1]["swing"]
    assert second.json()["data"]["results_hash"] == run["results_hash"]
    assert second.json()["data"]["input_hash"] == run["input_hash"]
    listed = await db_api_client.get("/api/v1/scenarios")
    assert listed.json()["data"]["items"] == []


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        (_request(model_key="nope"), 404, "scenario_model_not_found"),
        (_request(model_version=9), 404, "scenario_model_not_found"),
        (_request(horizon=99), 422, "invalid_scenario"),
        (_request(country_codes=["XX"]), 422, "invalid_scenario"),
        (_request(country_codes=["DEU"]), 422, "validation_error"),
        (_request(industry="spaceflight"), 422, "invalid_scenario"),
        (_request(inputs={"shock_pct": {"value": 999, "low": 0, "high": 999}}), 422, None),
        (_request(inputs={"shock_pct": {"value": 10, "low": 20, "high": 30}}), 422, None),
        (_request(inputs={"bogus": {"value": 1, "low": 1, "high": 1}}), 422, "invalid_scenario"),
    ],
)
async def test_run_rejects_bad_requests(
    db_api_client: httpx2.AsyncClient, body: dict[str, object], status: int, code: str | None
) -> None:
    response = await db_api_client.post("/api/v1/scenarios/run", json=body)
    assert response.status_code == status
    if code is not None:
        assert response.json()["code"] == code


async def test_save_reload_list_and_reproduce(
    limited_client: httpx2.AsyncClient, session: AsyncSession
) -> None:
    saved = await limited_client.post(
        "/api/v1/scenarios", json=_request(name="  Oil +50%  ", notes="Placeholder study")
    )
    assert saved.status_code == 201
    body = saved.json()["data"]
    assert body["name"] == "Oil +50%"
    assert body["reproduced"] is True
    scenario_id = body["id"]

    loaded = (await limited_client.get(f"/api/v1/scenarios/{scenario_id}")).json()["data"]
    assert loaded["reproduced"] is True
    assert loaded["results"] == body["results"]
    assert loaded["model"]["version"] == 1
    assert loaded["model"]["assumptions"] == body["model"]["assumptions"]
    assert loaded["input_hash"] == body["input_hash"]

    second = await limited_client.post(
        "/api/v1/scenarios", json=_request(name="Second", model_key="trade_restriction",
                                            horizon=12, inputs={})
    )  # fmt: skip
    assert second.status_code == 201
    page = (await limited_client.get("/api/v1/scenarios?limit=1")).json()["data"]
    assert [item["name"] for item in page["items"]] == ["Second"]
    assert page["items"][0]["model_title"] == "Trade restriction on an industry"
    assert page["items"][0]["headline_base_peak"] is not None
    rest = (
        await limited_client.get(f"/api/v1/scenarios?limit=1&cursor={page['next_cursor']}")
    ).json()["data"]
    assert [item["name"] for item in rest["items"]] == ["Oil +50%"]
    assert rest["next_cursor"] is None

    # Tampered stored results no longer reproduce.
    await session.execute(
        update(Scenario).where(Scenario.id == uuid.UUID(scenario_id)).values(results_hash="0" * 64)
    )
    reloaded = (await limited_client.get(f"/api/v1/scenarios/{scenario_id}")).json()["data"]
    assert reloaded["reproduced"] is False

    blocked = await limited_client.post("/api/v1/scenarios", json=_request(name="Third"))
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "rate_limited"
    # Running without saving is not limited.
    assert (await limited_client.post("/api/v1/scenarios/run", json=_request())).status_code == 200


async def test_missing_scenario_and_bad_cursor(db_api_client: httpx2.AsyncClient) -> None:
    missing = await db_api_client.get(f"/api/v1/scenarios/{uuid.uuid4()}")
    assert missing.status_code == 404
    assert missing.json()["code"] == "scenario_not_found"
    assert (await db_api_client.get("/api/v1/scenarios?cursor=nope")).status_code == 422
    blank = await db_api_client.post("/api/v1/scenarios", json=_request(name="   "))
    assert blank.status_code == 422
