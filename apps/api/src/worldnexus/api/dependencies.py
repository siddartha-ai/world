"""Dependency injection (ADR-0016).

Shared resources are created once in the application lifespan and stored in
:class:`AppResources`. Route functions receive them through the ``Annotated``
aliases below, never by reaching into ``app.state`` themselves, so tests can
swap any of them with ``app.dependency_overrides``.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from worldnexus.core.settings import Settings

# Something that opens a session as an async context manager (an async_sessionmaker).
type SessionFactory = Callable[[], AbstractAsyncContextManager[AsyncSession]]


@dataclass(frozen=True, slots=True)
class AppResources:
    """Process-wide resources owned by the application lifespan."""

    settings: Settings
    db_engine: AsyncEngine
    db_session_factory: async_sessionmaker[AsyncSession]
    redis: Redis


def get_resources(request: Request) -> AppResources:
    resources = getattr(request.app.state, "resources", None)
    if not isinstance(resources, AppResources):  # lifespan did not run
        msg = "Application resources are not initialised; was the lifespan started?"
        raise RuntimeError(msg)
    return resources


ResourcesDep = Annotated[AppResources, Depends(get_resources)]


def get_settings_dep(resources: ResourcesDep) -> Settings:
    return resources.settings


def get_db_engine(resources: ResourcesDep) -> AsyncEngine:
    return resources.db_engine


async def get_db_session(resources: ResourcesDep) -> AsyncIterator[AsyncSession]:
    """One session per request, closed afterwards. Callers commit explicitly;
    anything uncommitted is rolled back when the session closes."""
    async with resources.db_session_factory() as session:
        yield session


def get_db_session_factory(resources: ResourcesDep) -> SessionFactory:
    """For long-lived responses (streams) that open a short session per unit of work
    instead of holding the request's session."""
    return resources.db_session_factory


def get_redis(resources: ResourcesDep) -> Redis:
    return resources.redis


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
DbEngineDep = Annotated[AsyncEngine, Depends(get_db_engine)]
DbSessionDep = Annotated[AsyncSession, Depends(get_db_session)]
SessionFactoryDep = Annotated[SessionFactory, Depends(get_db_session_factory)]
RedisDep = Annotated[Redis, Depends(get_redis)]
