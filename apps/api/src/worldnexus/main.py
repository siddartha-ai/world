"""FastAPI application factory.

Run with ``uvicorn worldnexus.main:create_app --factory``.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from worldnexus import health
from worldnexus.core.redis import create_redis_client
from worldnexus.core.settings import Settings, get_settings
from worldnexus.db import create_async_db_engine


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application. Tests pass their own ``Settings``."""
    resolved = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.db_engine = create_async_db_engine(resolved)
        app.state.redis = create_redis_client(resolved)
        try:
            yield
        finally:
            await app.state.redis.aclose()
            await app.state.db_engine.dispose()

    app = FastAPI(title="WorldNexus API", version="0.1.0", lifespan=lifespan)
    app.state.settings = resolved
    app.include_router(health.router)
    return app
