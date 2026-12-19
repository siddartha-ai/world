"""Routes for country intelligence profiles. HTTP concerns only.

``GET /api/v1/countries/activity``: countries with events in a window, for the
geographic selector. ``GET /api/v1/countries/{code}/profile``: one country's
profile: overview, sections by kind of event (each with source attribution and
last-updated time), a daily timeline, related countries and organizations.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Path, Query

from worldnexus.api.dependencies import DbSessionDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.modules.analysis import country_profile as profiles
from worldnexus.modules.analysis.schemas import CountryActivityOut, CountryProfile

router = APIRouter(prefix="/countries", tags=["countries"])

DaysQuery = Annotated[
    int, Query(ge=1, le=profiles.MAX_WINDOW_DAYS, description="Window length, in days up to now")
]


@router.get("/activity", summary="Countries with recent events")
async def countries_activity(
    session: DbSessionDep, days: DaysQuery = 30
) -> ApiResponse[list[CountryActivityOut]]:
    """Countries that are the primary country of at least one event in the window, most
    active first, with the mean of their events' precise points (null without one)."""
    return envelope(await profiles.countries_activity(session, days=days, now=datetime.now(UTC)))


@router.get("/{code}/profile", summary="Country intelligence profile")
async def country_profile(
    session: DbSessionDep,
    code: Annotated[str, Path(min_length=2, max_length=3, description="ISO 3166-1 code")],
    days: DaysQuery = 30,
) -> ApiResponse[CountryProfile]:
    """What stored, sourced events say about the country: counts and lists, each event
    with its sources. Sections no connected source covers are ``unavailable``; nothing
    is estimated, scored or rated."""
    return envelope(await profiles.country_profile(session, code, days=days, now=datetime.now(UTC)))
