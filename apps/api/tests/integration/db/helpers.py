"""Assertions for database-level constraint violations."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from psycopg import errors as pg_errors
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession


@asynccontextmanager
async def violates(session: AsyncSession, constraint: str) -> AsyncIterator[None]:
    """Expect the block (plus a flush) to fail on the named database constraint.

    Runs in a savepoint so the test's transaction stays usable afterwards.
    """
    with pytest.raises(DBAPIError) as caught:
        async with session.begin_nested():
            yield
            await session.flush()
    original = caught.value.orig
    assert isinstance(original, pg_errors.IntegrityError), repr(original)
    assert original.diag.constraint_name == constraint
