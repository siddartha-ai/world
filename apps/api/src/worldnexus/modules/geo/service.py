"""Geo module services: country lookups for other modules and the API."""

import uuid
from collections.abc import Iterable

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.modules.geo.repository import CountryRepository
from worldnexus.modules.geo.schemas import CountryOut


async def country_ids_by_alpha2(
    session: AsyncSession, codes: Iterable[str]
) -> dict[str, uuid.UUID]:
    """Map ISO 3166-1 alpha-2 codes to ``geo_country`` ids. Unknown codes are left out."""
    return await CountryRepository(session).ids_by_alpha2(sorted({c.upper() for c in codes}))


async def alpha2_by_country_ids(
    session: AsyncSession, ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, str]:
    return await CountryRepository(session).alpha2_by_ids(sorted(set(ids)))


async def list_countries(session: AsyncSession) -> list[CountryOut]:
    """All countries, sorted by name."""
    return [
        CountryOut(code=c.iso_alpha2, alpha3=c.iso_alpha3, name=c.name)
        for c in await CountryRepository(session).list_all()
    ]


async def get_country(session: AsyncSession, code: str) -> CountryOut | None:
    """One country by ISO 3166-1 alpha-2 or alpha-3 code (any case), or None."""
    if len(code.strip()) not in (2, 3):
        return None
    country = await CountryRepository(session).get_by_iso_code(code)
    if country is None:
        return None
    return CountryOut(code=country.iso_alpha2, alpha3=country.iso_alpha3, name=country.name)


async def countries_by_alpha2(session: AsyncSession, codes: Iterable[str]) -> dict[str, CountryOut]:
    """Known countries among ``codes``, by alpha-2 code."""
    wanted = {c.upper() for c in codes}
    return {c.code: c for c in await list_countries(session) if c.code in wanted}
