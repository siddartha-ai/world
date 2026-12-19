"""Async engine factory and connectivity check (psycopg 3, ADR-0004)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from worldnexus.core.settings import Settings

_CONNECT_TIMEOUT_SECONDS = 2
# Every session reads and writes timestamptz in UTC, whatever the server default.
UTC_SESSION_OPTIONS = "-c timezone=UTC"


def create_async_db_engine(settings: Settings) -> AsyncEngine:
    """Create the API's async engine. Connections are opened lazily."""
    return create_async_engine(
        str(settings.database_url),
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        pool_recycle=settings.db_pool_recycle_seconds,
        connect_args={"connect_timeout": _CONNECT_TIMEOUT_SECONDS, "options": UTC_SESSION_OPTIONS},
    )


async def ping_database(engine: AsyncEngine) -> bool:
    """Return True if the database answers a trivial query."""
    async with engine.connect() as connection:
        result = await connection.execute(text("SELECT 1"))
        value: int = result.scalar_one()
        return value == 1
