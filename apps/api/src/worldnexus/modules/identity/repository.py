"""Data access for the identity module. Private to the module."""

from collections.abc import Sequence

from sqlalchemy import func, select

from worldnexus.db.repository import Repository
from worldnexus.modules.identity.models import ApiKey, User


class UserRepository(Repository[User]):
    model = User

    async def get_by_email(self, email: str) -> User | None:
        """Case-insensitive lookup, matching the unique index on ``lower(email)``."""
        statement = select(User).where(func.lower(User.email) == email.strip().lower())
        return await self.session.scalar(statement)

    async def list_active(self, *, limit: int = 100) -> Sequence[User]:
        statement = (
            select(User).where(User.is_active.is_(True)).order_by(User.created_at).limit(limit)
        )
        return (await self.session.scalars(statement)).all()


class ApiKeyRepository(Repository[ApiKey]):
    model = ApiKey

    async def get_by_prefix(self, prefix: str) -> ApiKey | None:
        return await self.session.scalar(select(ApiKey).where(ApiKey.prefix == prefix))

    async def list_all(self) -> Sequence[ApiKey]:
        return (await self.session.scalars(select(ApiKey).order_by(ApiKey.created_at))).all()

    async def names_by_prefix(self, prefixes: Sequence[str]) -> dict[str, str]:
        if not prefixes:
            return {}
        rows = await self.session.execute(
            select(ApiKey.prefix, ApiKey.name).where(ApiKey.prefix.in_(prefixes))
        )
        return {row[0]: row[1] for row in rows}
