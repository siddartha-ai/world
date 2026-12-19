"""Routes for the Global Impact Graph (ADR-0031). HTTP concerns only.

``GET /api/v1/analysis/impact-graph/seeds``: recent events with the most
correlations, as starting points. ``GET /api/v1/analysis/impact-graph/node``:
one node (event, country, entity or industry) with its neighbours and the edges
to them, each labelled direct, inferred or hypothetical and backed by sources.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Query

from worldnexus.api.dependencies import DbSessionDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.modules.analysis import impact_graph
from worldnexus.modules.analysis.schemas import ImpactExpansion, ImpactSeed

router = APIRouter(prefix="/analysis/impact-graph", tags=["analysis"])

DaysQuery = Annotated[int, Query(ge=1, le=365, description="Event window, in days up to now")]


@router.get("/seeds", summary="Starting points for the impact graph")
async def impact_seeds(
    session: DbSessionDep,
    days: DaysQuery = 90,
    limit: Annotated[int, Query(ge=1, le=30)] = 12,
) -> ApiResponse[list[ImpactSeed]]:
    """Events that occurred in the window, most active correlations first."""
    return envelope(
        await impact_graph.impact_seeds(session, now=datetime.now(UTC), days=days, limit=limit)
    )


@router.get("/node", summary="Expand one impact graph node")
async def impact_node(
    session: DbSessionDep,
    id: Annotated[
        str,
        Query(
            min_length=3,
            max_length=400,
            description="event:<uuid>, country:<alpha-2>, industry:<name> or "
            "entity:<organization|company|location>:<name>",
        ),
    ],
    days: DaysQuery = 90,
    limit: Annotated[int, Query(ge=1, le=impact_graph.MAX_PAGE)] = impact_graph.DEFAULT_PAGE,
    cursor: Annotated[str | None, Query(max_length=8)] = None,
) -> ApiResponse[ImpactExpansion]:
    """An event returns all its (bounded) neighbours: countries, named organizations,
    places and industries, correlated and linked events. A country, entity or industry
    returns a page of its events in the window, newest first; follow ``next_cursor``.
    Edges never claim that one event caused another unless a quoted source says so."""
    return envelope(
        await impact_graph.expand_node(
            session, id, now=datetime.now(UTC), days=days, limit=limit, cursor=cursor
        )
    )
