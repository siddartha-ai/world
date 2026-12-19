"""Scenario Lab service (ADR-0032): runs the deterministic models, saves and reloads runs.

No HTTP types here. Runs never read source observations; countries and industry
label a scenario and are checked against the geo module and the analysis
module's industry list.
"""

import uuid
from dataclasses import asdict
from typing import Any, Final

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.core.errors import AppError
from worldnexus.modules.analysis import INDUSTRY_NAMES
from worldnexus.modules.geo import countries_by_alpha2
from worldnexus.modules.scenarios import engine
from worldnexus.modules.scenarios.library import get_model, latest_models
from worldnexus.modules.scenarios.models import Scenario
from worldnexus.modules.scenarios.repository import ScenarioRepository
from worldnexus.modules.scenarios.schemas import (
    ParameterInput,
    SavedScenario,
    SaveScenarioRequest,
    ScenarioCatalog,
    ScenarioListItem,
    ScenarioModelSpec,
    ScenarioPage,
    ScenarioRef,
    ScenarioRequest,
    ScenarioResults,
    ScenarioRun,
)

MAX_PAGE: Final = 50


class ScenarioModelNotFoundError(AppError):
    status_code = 404
    title = "Not Found"
    code = "scenario_model_not_found"


class InvalidScenarioError(AppError):
    status_code = 422
    title = "Unprocessable Content"
    code = "invalid_scenario"


class ScenarioNotFoundError(AppError):
    status_code = 404
    title = "Not Found"
    code = "scenario_not_found"


def catalog() -> ScenarioCatalog:
    return ScenarioCatalog(
        models=[ScenarioModelSpec.model_validate(m.spec()) for m in latest_models()],
        industries=list(INDUSTRY_NAMES),
    )


def _model(key: str, version: int | None) -> engine.ScenarioModel:
    model = get_model(key, version)
    if model is None:
        suffix = f" version {version}" if version is not None else ""
        raise ScenarioModelNotFoundError(f"No scenario model {key!r}{suffix}.")
    return model


def _values(inputs: dict[str, ParameterInput]) -> dict[str, engine.ParameterValue]:
    return {k: engine.ParameterValue(v.value, v.low, v.high) for k, v in inputs.items()}


def _inputs_json(resolved: dict[str, engine.ParameterValue]) -> dict[str, dict[str, float]]:
    return {k: {"value": v.value, "low": v.low, "high": v.high} for k, v in resolved.items()}


def _results_json(results: engine.ScenarioResults) -> dict[str, Any]:
    # Any: a JSON document (dataclasses converted to dicts).
    return asdict(results)


async def _countries(session: AsyncSession, codes: list[str]) -> list[ScenarioRef]:
    known = await countries_by_alpha2(session, codes)
    unknown = [code for code in codes if code not in known]
    if unknown:
        raise InvalidScenarioError(f"Unknown country codes: {', '.join(unknown)}.")
    return [ScenarioRef(code=code, name=known[code].name) for code in codes]


def _industry(industry: str | None) -> str | None:
    if industry is None or not industry.strip():
        return None
    key = industry.strip().lower()
    if key not in INDUSTRY_NAMES:
        raise InvalidScenarioError(
            f"Unknown industry {industry!r}; choose one of {', '.join(INDUSTRY_NAMES)}."
        )
    return key


def _compute(
    model: engine.ScenarioModel, request: ScenarioRequest
) -> tuple[dict[str, engine.ParameterValue], dict[str, Any], str, str]:
    try:
        resolved = engine.resolve_inputs(model, _values(request.inputs))
        results = _results_json(engine.run(model, resolved, request.horizon))
    except engine.ScenarioInputError as exc:
        raise InvalidScenarioError(str(exc)) from exc
    input_hash = engine.digest(engine.input_fingerprint(model, resolved, request.horizon))
    return resolved, results, input_hash, engine.digest(results)


async def run_scenario(session: AsyncSession, request: ScenarioRequest) -> ScenarioRun:
    """Compute a scenario without saving it."""
    model = _model(request.model_key, request.model_version)
    countries = await _countries(session, request.country_codes)
    industry = _industry(request.industry)
    resolved, results, input_hash, results_hash = _compute(model, request)
    return ScenarioRun(
        disclaimer=engine.DISCLAIMER,
        model=ScenarioModelSpec.model_validate(model.spec()),
        horizon=request.horizon,
        inputs={k: ParameterInput.model_validate(v) for k, v in _inputs_json(resolved).items()},
        countries=countries,
        industry=industry,
        input_hash=input_hash,
        results_hash=results_hash,
        results=ScenarioResults.model_validate(results),
    )


async def save_scenario(session: AsyncSession, request: SaveScenarioRequest) -> SavedScenario:
    """Compute and store a scenario with its model version and assumptions."""
    model = _model(request.model_key, request.model_version)
    countries = await _countries(session, request.country_codes)
    industry = _industry(request.industry)
    resolved, results, input_hash, results_hash = _compute(model, request)
    row = await ScenarioRepository(session).add(
        Scenario(
            name=request.name,
            notes=(request.notes or "").strip() or None,
            model_key=model.key,
            model_version=model.version,
            model_spec=model.spec(),
            horizon=request.horizon,
            inputs=_inputs_json(resolved),
            country_codes=[c.code for c in countries],
            industry=industry,
            input_hash=input_hash,
            results=results,
            results_hash=results_hash,
        )
    )
    await session.commit()
    return _saved(row, countries, reproduced=True)


def _reproduced(row: Scenario) -> bool | None:
    """Recompute the stored inputs with the stored model version, if it still exists."""
    model = get_model(row.model_key, row.model_version)
    if model is None:
        return None
    inputs = {
        k: engine.ParameterValue(v["value"], v["low"], v["high"]) for k, v in row.inputs.items()
    }
    try:
        results = _results_json(engine.run(model, inputs, row.horizon))
    except engine.ScenarioInputError:
        return False
    return engine.digest(results) == row.results_hash


def _saved(
    row: Scenario, countries: list[ScenarioRef], *, reproduced: bool | None
) -> SavedScenario:
    return SavedScenario(
        id=row.id,
        name=row.name,
        notes=row.notes,
        created_at=row.created_at,
        disclaimer=engine.DISCLAIMER,
        model=ScenarioModelSpec.model_validate(row.model_spec),
        horizon=row.horizon,
        inputs={k: ParameterInput.model_validate(v) for k, v in row.inputs.items()},
        countries=countries,
        industry=row.industry,
        input_hash=row.input_hash,
        results_hash=row.results_hash,
        results=ScenarioResults.model_validate(row.results),
        reproduced=reproduced,
    )


async def get_scenario(session: AsyncSession, scenario_id: uuid.UUID) -> SavedScenario:
    row = await ScenarioRepository(session).get(scenario_id)
    if row is None:
        raise ScenarioNotFoundError("No saved scenario with that id.")
    known = await countries_by_alpha2(session, row.country_codes)
    countries = [
        ScenarioRef(code=code, name=known[code].name if code in known else code)
        for code in row.country_codes
    ]
    return _saved(row, countries, reproduced=_reproduced(row))


def _headline_peak(row: Scenario) -> float | None:
    headline = row.results.get("headline_metric")
    for case in row.results.get("cases", []):
        if case.get("case") == "base":
            peak = case.get("summary", {}).get(headline, {}).get("peak")
            return float(peak) if isinstance(peak, int | float) else None
    return None


async def list_scenarios(session: AsyncSession, *, limit: int, cursor: str | None) -> ScenarioPage:
    before: uuid.UUID | None = None
    if cursor:
        try:
            before = uuid.UUID(cursor)
        except ValueError as exc:
            raise InvalidScenarioError("Invalid cursor.") from exc
    limit = max(1, min(limit, MAX_PAGE))
    rows = await ScenarioRepository(session).page(limit=limit + 1, before=before)
    items = [
        ScenarioListItem(
            id=row.id,
            name=row.name,
            created_at=row.created_at,
            model_key=row.model_key,
            model_version=row.model_version,
            model_title=str(row.model_spec.get("title", row.model_key)),
            horizon=row.horizon,
            period_unit=str(row.results.get("period_unit", "")),
            country_codes=list(row.country_codes),
            industry=row.industry,
            headline_metric=str(row.results.get("headline_metric", "")),
            headline_base_peak=_headline_peak(row),
        )
        for row in rows[:limit]
    ]
    next_cursor = str(rows[limit - 1].id) if len(rows) > limit else None
    return ScenarioPage(items=items, next_cursor=next_cursor)
