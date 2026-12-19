"""FastAPI application factory.

Run with ``uvicorn worldnexus.main:create_app --factory``.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from worldnexus import __version__
from worldnexus.api import v1
from worldnexus.api.body_limit import BodySizeLimitMiddleware
from worldnexus.api.dependencies import AppResources
from worldnexus.api.errors import register_exception_handlers
from worldnexus.api.metrics import router as metrics_router
from worldnexus.api.middleware import REQUEST_ID_HEADER, RequestContextMiddleware
from worldnexus.core.logging import configure_logging
from worldnexus.core.redis import create_redis_client
from worldnexus.core.settings import Settings, get_settings
from worldnexus.db import create_async_db_engine, create_async_session_factory

_DESCRIPTION = """
Open-source global intelligence platform API.

**Conventions** (ADR-0008, ADR-0016)

- Successful responses: `{"data": ..., "meta": {"request_id": ...}}`.
- Errors: RFC 9457 Problem Details (`application/problem+json`) with `code`
  and `request_id` members.
- Every response carries an `X-Request-ID` header. Send your own (letters,
  digits, `.`, `_`, `-`; at most 128 characters) to correlate requests.
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application. Tests pass their own ``Settings``."""
    resolved = settings or get_settings()
    configure_logging(resolved.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_async_db_engine(resolved)
        redis = create_redis_client(resolved)
        app.state.resources = AppResources(
            settings=resolved,
            db_engine=engine,
            db_session_factory=create_async_session_factory(engine),
            redis=redis,
        )
        try:
            yield
        finally:
            await redis.aclose()
            await engine.dispose()

    app = FastAPI(
        title="WorldNexus API",
        version=__version__,
        description=_DESCRIPTION,
        lifespan=lifespan,
        openapi_url=f"{v1.API_V1_PREFIX}/openapi.json",
        docs_url=f"{v1.API_V1_PREFIX}/docs",
        redoc_url=f"{v1.API_V1_PREFIX}/redoc",
        license_info={"name": "Apache-2.0", "identifier": "Apache-2.0"},
    )
    register_exception_handlers(app)

    # add_middleware wraps the app, so the last one added runs first.
    if resolved.cors_allow_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=resolved.cors_allow_origins,
            allow_methods=["GET"],
            allow_headers=[REQUEST_ID_HEADER, "X-API-Key", "Last-Event-ID"],
            expose_headers=[
                REQUEST_ID_HEADER,
                "RateLimit-Limit",
                "RateLimit-Remaining",
                "RateLimit-Reset",
                "Retry-After",
            ],
            allow_credentials=False,
        )
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=resolved.max_request_body_bytes)
    app.add_middleware(RequestContextMiddleware)

    app.include_router(v1.router)
    app.include_router(metrics_router)
    return app
