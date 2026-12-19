"""Geo routes: reference data about countries. HTTP concerns only."""

from typing import Annotated

from fastapi import APIRouter, Path, Response

from worldnexus.api.dependencies import DbSessionDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.core.errors import AppError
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


class CountryNotFoundError(AppError):
    status_code = 404
    title = "Country not found"
    code = "country_not_found"


@router.get("/{code}", summary="Get one country")
async def get_country(
    session: DbSessionDep,
    response: Response,
    code: Annotated[
        str,
        Path(pattern=r"^[A-Za-z]{2,3}$", description="ISO 3166-1 alpha-2 or alpha-3 code"),
    ],
) -> ApiResponse[CountryOut]:
    """One ISO 3166-1 country. Its intelligence profile, built from stored events,
    is at `/countries/{code}/profile`."""
    country = await service.get_country(session, code)
    if country is None:
        raise CountryNotFoundError(detail="No ISO 3166-1 country has this code.")
    response.headers["Cache-Control"] = f"public, max-age={_COUNTRY_CACHE_SECONDS}"
    return envelope(country)
