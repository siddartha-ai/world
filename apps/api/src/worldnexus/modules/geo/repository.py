"""Data access for the geo module. Private to the module."""

from collections.abc import Sequence

from sqlalchemy import select

from worldnexus.db.repository import Repository
from worldnexus.modules.geo.models import Country


class CountryRepository(Repository[Country]):
    model = Country

    async def get_by_iso_code(self, code: str) -> Country | None:
        """Look up by ISO 3166-1 alpha-2 or alpha-3 code, case-insensitively."""
        normalized = code.strip().upper()
        column = Country.iso_alpha2 if len(normalized) == 2 else Country.iso_alpha3
        return await self.session.scalar(select(Country).where(column == normalized))

    async def list_all(self) -> Sequence[Country]:
        return (await self.session.scalars(select(Country).order_by(Country.name))).all()
