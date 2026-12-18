"""Data access for the identity module. Private to the module."""

from collections.abc import Sequence

from sqlalchemy import func, select

from worldnexus.db.repository import Repository
from worldnexus.modules.identity.models import User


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
