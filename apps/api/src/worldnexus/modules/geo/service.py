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
