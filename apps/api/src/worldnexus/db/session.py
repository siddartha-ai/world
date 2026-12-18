"""Async session factory for the API (ADR-0004).

Sync sessions for Celery tasks are added together with the Celery app.
"""

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker


def create_async_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Sessions that keep loaded attributes after commit, for returning DTOs."""
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
