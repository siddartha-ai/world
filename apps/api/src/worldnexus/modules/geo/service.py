"""Geo module services: country lookups for other modules."""

import uuid
from collections.abc import Iterable

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.modules.geo.repository import CountryRepository


async def country_ids_by_alpha2(
    session: AsyncSession, codes: Iterable[str]
) -> dict[str, uuid.UUID]:
    """Map ISO 3166-1 alpha-2 codes to ``geo_country`` ids. Unknown codes are left out."""
    return await CountryRepository(session).ids_by_alpha2(sorted({c.upper() for c in codes}))


async def alpha2_by_country_ids(
    session: AsyncSession, ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, str]:
    return await CountryRepository(session).alpha2_by_ids(sorted(set(ids)))
