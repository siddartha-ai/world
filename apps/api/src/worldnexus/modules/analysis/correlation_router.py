"""Route for the knowledge graph (ADR-0028). HTTP concerns only.

``GET /api/v1/analysis/events/{event_id}/correlations``: the event's
cross-category correlations as nodes (events) and directed edges (driver to
exposed event), each with its label, confidence, evidence and explanation.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from worldnexus.api.dependencies import DbSessionDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.modules.analysis import service
from worldnexus.modules.analysis.schemas import EventCorrelationGraph

router = APIRouter(prefix="/analysis", tags=["analysis"])


@router.get("/events/{event_id}/correlations", summary="Correlation graph for an event")
async def event_correlations(
    event_id: uuid.UUID,
    session: DbSessionDep,
    depth: Annotated[int, Query(ge=1, le=2, description="Hops from the event")] = 1,
    include_stale: Annotated[
        bool,
        Query(description="Also return expired and switched-off correlations"),
    ] = False,
) -> ApiResponse[EventCorrelationGraph]:
    """Labels: ``directly_documented`` (a source attributes the link, quoted),
    ``strongly_supported`` (time, place and category fit plus a shared detail),
    ``potential_association`` (time, place and category fit) and ``hypothesis`` (weak
    signal). Only the first states a cause, and only as the source's claim; timing
    alone never makes a correlation."""
    return envelope(
        await service.event_correlations(
            session, event_id, depth=depth, include_stale=include_stale
        )
    )
