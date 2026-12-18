"""Geo routes: reference data about countries. HTTP concerns only."""

from fastapi import APIRouter, Response

from worldnexus.api.dependencies import DbSessionDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.modules.geo import service
from worldnexus.modules.geo.schemas import CountryOut

router = APIRouter(prefix="/countries", tags=["geo"])

# The ISO 3166 list changes only when a migration reloads it.
_COUNTRY_CACHE_SECONDS = 3600


@router.get("", summary="List countries")
async def list_countries(
    session: DbSessionDep, response: Response
) -> ApiResponse[list[CountryOut]]:
    """Every ISO 3166-1 country known to WorldNexus, sorted by name. Use the
    ``code`` (alpha-2) value for the ``country`` filter of other endpoints."""
    response.headers["Cache-Control"] = f"public, max-age={_COUNTRY_CACHE_SECONDS}"
    return envelope(await service.list_countries(session))
