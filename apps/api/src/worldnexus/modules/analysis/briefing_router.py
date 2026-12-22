"""Route for the intelligence briefing. HTTP concerns only.

``GET /api/v1/analysis/briefing``: the notable events of a window with their
stored summaries and sources, for the same filters as the events endpoints.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime

from worldnexus.api.dependencies import DbSessionDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.modules.analysis import briefing as briefings
from worldnexus.modules.analysis.schemas import Briefing
from worldnexus.modules.events import SeverityLevel, event_filters
from worldnexus.plugins import PluginHost, get_plugin_host

router = APIRouter(prefix="/analysis", tags=["analysis"])


@router.get("/briefing", summary="Intelligence briefing")
async def briefing(
    session: DbSessionDep,
    plugins: Annotated[PluginHost, Depends(get_plugin_host)],
    category: Annotated[
        list[str] | None,
        Query(max_length=50, description="Category or subcategory slug; repeat for several"),
    ] = None,
    country: Annotated[
        list[Annotated[str, Query(pattern=r"^[A-Za-z]{2}$")]] | None,
        Query(max_length=50, description="ISO 3166-1 alpha-2 code; repeat for several"),
    ] = None,
    severity: Annotated[
        list[SeverityLevel] | None,
        Query(max_length=5, description="Severity level; repeat for several"),
    ] = None,
    start: Annotated[
        AwareDatetime | None,
        Query(description="Occurred at or after (default: 24 hours before the end)"),
    ] = None,
    end: Annotated[
        AwareDatetime | None, Query(description="Occurred before (default: now)")
    ] = None,
    bbox: Annotated[
        str | None, Query(max_length=120, description="min_lon,min_lat,max_lon,max_lat (WGS 84)")
    ] = None,
    limit: Annotated[
        int, Query(ge=1, le=briefings.MAX_EVENTS, description="Events to list")
    ] = briefings.DEFAULT_EVENTS,
) -> ApiResponse[Briefing]:
    """Counts for the window and its notable events, one per group of reports, each with
    its stored summary and sources. Ordered by severity, number of reports and time;
    ``method`` and ``limitations`` say what that does and does not mean. ``findings``
    come from enabled plugins. No language model is called."""
    filters = event_filters(None, category, country, severity, None, start, end, bbox)
    return envelope(
        await briefings.briefing(
            session, filters, limit=limit, now=datetime.now(UTC), tools=plugins.tools()
        )
    )
