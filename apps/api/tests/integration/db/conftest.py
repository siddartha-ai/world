"""Database fixtures: a throwaway database migrated with Alembic, one per test session.

Each test gets an ``AsyncSession`` inside a transaction that is rolled back
afterwards, so tests never see each other's rows. The developer's own
database is never touched.
"""

import secrets
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import httpx2
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from tests.conftest import api_client
from worldnexus.api.dependencies import get_db_session
from worldnexus.core.settings import Settings
from worldnexus.db.engine import UTC_SESSION_OPTIONS
from worldnexus.main import create_app

API_ROOT = Path(__file__).resolve().parents[3]


def alembic_config(database_url: str) -> Config:
    config = Config(str(API_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(API_ROOT / "alembic"))
    config.attributes["database_url"] = database_url
    config.attributes["configure_logger"] = False
    return config


class ScratchDatabases:
    """Creates and drops uniquely named databases next to the configured one."""

    def __init__(self, settings: Settings) -> None:
        self._admin_url = make_url(str(settings.database_url))
        self._created: list[str] = []

    def create(self) -> str:
        name = f"worldnexus_test_{secrets.token_hex(6)}"
        self._execute(f'CREATE DATABASE "{name}"')
        self._created.append(name)
        return self._admin_url.set(database=name).render_as_string(hide_password=False)

    def drop_all(self) -> None:
        for name in self._created:
            self._execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        self._created.clear()

    def _execute(self, sql: str) -> None:
        engine = create_engine(self._admin_url, isolation_level="AUTOCOMMIT")
        try:
            with engine.connect() as connection:
                connection.execute(text(sql))
        finally:
            engine.dispose()


@pytest.fixture(scope="session")
def scratch_databases() -> Iterator[ScratchDatabases]:
    try:
        settings = Settings()
    except ValueError as exc:  # pragma: no cover - configuration problem, not a test result
        pytest.fail(f"Database tests need DATABASE_URL and REDIS_URL: {exc}")
    databases = ScratchDatabases(settings)
    yield databases
    databases.drop_all()


@pytest.fixture(scope="session")
def migrated_database_url(scratch_databases: ScratchDatabases) -> str:
    """A clean database upgraded to Alembic head, shared by the session's tests."""
    url = scratch_databases.create()
    command.upgrade(alembic_config(url), "head")
    return url


@pytest.fixture
async def session(migrated_database_url: str) -> AsyncIterator[AsyncSession]:
    """A session whose work is rolled back after the test.

    ``create_savepoint`` makes the session's own commits and ``begin_nested``
    blocks use savepoints inside the outer transaction.
    """
    engine = create_async_engine(
        migrated_database_url, connect_args={"options": UTC_SESSION_OPTIONS}
    )
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            db_session = AsyncSession(
                bind=connection,
                join_transaction_mode="create_savepoint",
                expire_on_commit=False,
                autoflush=False,
            )
            try:
                yield db_session
            finally:
                await db_session.close()
                await transaction.rollback()
    finally:
        await engine.dispose()


@pytest.fixture
async def db_api_client(session: AsyncSession) -> AsyncIterator[httpx2.AsyncClient]:
    """An API client whose requests use the test's rolled-back ``session``.

    Read endpoints see rows the test added without committing them.
    """
    app = create_app(Settings())

    async def _test_session() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_db_session] = _test_session
    async with api_client(app) as client:
        yield client
