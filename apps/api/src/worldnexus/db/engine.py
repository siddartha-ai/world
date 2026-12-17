"""Async engine factory and connectivity check (psycopg 3, ADR-0004)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from worldnexus.core.settings import Settings

_CONNECT_TIMEOUT_SECONDS = 2


def create_async_db_engine(settings: Settings) -> AsyncEngine:
    """Create the API's async engine. Connections are opened lazily."""
    return create_async_engine(
        str(settings.database_url),
        pool_pre_ping=True,
        connect_args={"connect_timeout": _CONNECT_TIMEOUT_SECONDS},
    )


async def ping_database(engine: AsyncEngine) -> bool:
    """Return True if the database answers a trivial query."""
    async with engine.connect() as connection:
        result = await connection.execute(text("SELECT 1"))
        value: int = result.scalar_one()
        return value == 1
