"""Base class for module repositories: the only layer that talks SQL (CLAUDE.md §3).

Repositories flush but never commit. The caller (a service, eventually) owns
the transaction, so several repository calls succeed or fail together.
"""

import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.db.base import Base


class Repository[ModelT: Base]:
    """Generic add/get/delete for one model. Subclasses set ``model``."""

    model: type[ModelT]

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, instance: ModelT) -> ModelT:
        """Insert ``instance`` and flush, so database defaults (id, timestamps) are loaded."""
        self.session.add(instance)
        await self.session.flush()
        return instance

    async def add_all(self, instances: Sequence[ModelT]) -> Sequence[ModelT]:
        self.session.add_all(instances)
        await self.session.flush()
        return instances

    async def get(self, id_: uuid.UUID) -> ModelT | None:
        return await self.session.get(self.model, id_)

    async def delete(self, instance: ModelT) -> None:
        """Delete and flush; database ON DELETE rules (CASCADE/RESTRICT/SET NULL) apply."""
        await self.session.delete(instance)
        await self.session.flush()
