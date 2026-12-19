"""Routes for the Scenario Lab (ADR-0032). HTTP concerns only.

Every result is hypothetical output of a deterministic model, labelled as such;
nothing here is a forecast or an observation.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request, status

from worldnexus.api.dependencies import DbSessionDep, RedisDep, SettingsDep
from worldnexus.api.rate_limit import check_rate
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.modules.scenarios import service
from worldnexus.modules.scenarios.schemas import (
    SavedScenario,
    SaveScenarioRequest,
    ScenarioCatalog,
    ScenarioPage,
    ScenarioRequest,
    ScenarioRun,
)

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


@router.get("/models", summary="List scenario models")
async def scenario_models() -> ApiResponse[ScenarioCatalog]:
    """The latest version of each model with its parameters (bounds, defaults, plausible
    ranges), output metrics, assumptions and formulas, and the industries to choose from."""
    return envelope(service.catalog())


@router.post("/run", summary="Compute a scenario without saving it")
async def run_scenario(body: ScenarioRequest, session: DbSessionDep) -> ApiResponse[ScenarioRun]:
    """Runs the base, best and worst cases and a one-at-a-time sensitivity table. The
    response is marked ``hypothetical``; same inputs, same results."""
    return envelope(await service.run_scenario(session, body))


@router.post("", status_code=status.HTTP_201_CREATED, summary="Save a scenario")
async def save_scenario(
    body: SaveScenarioRequest,
    request: Request,
    session: DbSessionDep,
    settings: SettingsDep,
    redis: RedisDep,
) -> ApiResponse[SavedScenario]:
    """Computes and stores the scenario with its model version, assumptions, inputs and
    input hash. Limited per client IP (``SCENARIO_RATE_LIMIT_PER_MINUTE``)."""
    limit = settings.scenario_rate_limit_per_minute
    await check_rate(
        request,
        redis,
        scope="scenarios",
        limit=limit,
        now=datetime.now(UTC),
        message=f"At most {limit} saved scenarios per minute; try again in a minute.",
    )
    return envelope(await service.save_scenario(session, body))


@router.get("", summary="List saved scenarios")
async def list_scenarios(
    session: DbSessionDep,
    limit: Annotated[int, Query(ge=1, le=service.MAX_PAGE)] = 20,
    cursor: Annotated[str | None, Query(max_length=36)] = None,
) -> ApiResponse[ScenarioPage]:
    """Newest first; follow ``next_cursor``."""
    return envelope(await service.list_scenarios(session, limit=limit, cursor=cursor))


@router.get("/{scenario_id}", summary="Get a saved scenario")
async def get_scenario(scenario_id: uuid.UUID, session: DbSessionDep) -> ApiResponse[SavedScenario]:
    """The stored run. ``reproduced`` says whether recomputing its inputs with the stored
    model version gives the stored results."""
    return envelope(await service.get_scenario(session, scenario_id))
