"""Routes for risk indicators (ADR-0041). HTTP concerns only.

Indicators describe stored events with their uncertainty; they are not forecasts.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Path, Query

from worldnexus.api.dependencies import DbSessionDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.modules.risk import service
from worldnexus.modules.risk.schemas import CountryRisk, RiskOverview

router = APIRouter(prefix="/risk", tags=["risk"])

WindowQuery = Annotated[
    int,
    Query(
        description="Length in days of the current window and of each baseline window: 7 or 30",
        json_schema_extra={"enum": list(service.WINDOW_DAYS)},
    ),
]


@router.get("/overview", summary="Countries with unusual activity")
async def risk_overview(
    session: DbSessionDep, window_days: WindowQuery = 30
) -> ApiResponse[RiskOverview]:
    """Country and category pairs whose events in the latest window are above the range
    usual for them over the previous eight windows, largest ratio first (at most 50),
    and how many pairs are in each state."""
    return envelope(
        await service.risk_overview(session, window_days=window_days, now=datetime.now(UTC))
    )


@router.get("/countries/{code}", summary="Risk indicators for a country")
async def country_risk(
    session: DbSessionDep,
    code: Annotated[str, Path(min_length=2, max_length=3, description="ISO 3166-1 code")],
    window_days: WindowQuery = 30,
) -> ApiResponse[CountryRisk]:
    """Per category: activity against the usual range, severity mix and the country's
    share of the category's events, each with its inputs and uncertainty. Dependencies
    are unavailable (no connected source). No combined score."""
    return envelope(
        await service.country_risk(session, code, window_days=window_days, now=datetime.now(UTC))
    )
