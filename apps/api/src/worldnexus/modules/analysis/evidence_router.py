"""Route for the evidence panel (ADR-0027). HTTP concerns only.

``GET /api/v1/analysis/events/{event_id}/evidence``: the event's current
claims, each with supporting, contradicting and context evidence, the
independent origins behind it and its assessment history.
"""

import uuid

from fastapi import APIRouter

from worldnexus.api.dependencies import DbSessionDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.modules.analysis import service
from worldnexus.modules.analysis.schemas import EventEvidence

router = APIRouter(prefix="/analysis", tags=["analysis"])


@router.get("/events/{event_id}/evidence", summary="Claims and evidence for an event")
async def event_evidence(event_id: uuid.UUID, session: DbSessionDep) -> ApiResponse[EventEvidence]:
    """Claims are ``supported`` only with two independent origins (or the primary source
    that measured the value) and no contradiction; any independent contradiction makes
    them ``disputed``; everything else is ``unverified``. Copies of one report (same
    publisher, syndicated text, one wire story or press release) count as one origin.
    Labels say who speaks; no source is "verified" because it is stored or reachable."""
    return envelope(await service.event_evidence(session, event_id))
