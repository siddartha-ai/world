"""All SQL for the scenarios module."""

import uuid
from collections.abc import Sequence

from sqlalchemy import select

from worldnexus.db.repository import Repository
from worldnexus.modules.scenarios.models import Scenario


class ScenarioRepository(Repository[Scenario]):
    model = Scenario

    async def page(self, *, limit: int, before: uuid.UUID | None) -> Sequence[Scenario]:
        """Newest first (ids are UUIDv7, so time-ordered); ``before`` continues a page."""
        query = select(Scenario).order_by(Scenario.id.desc()).limit(limit)
        if before is not None:
            query = query.where(Scenario.id < before)
        return (await self.session.scalars(query)).all()
