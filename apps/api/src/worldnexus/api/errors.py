"""Centralized exception handling: every error becomes a Problem Details body.

Handlers registered here cover HTTP errors raised by routing and FastAPI,
request validation errors, :class:`~worldnexus.core.errors.AppError`, and a
database or Redis that cannot be reached (503 with ``Retry-After``).
Unhandled exceptions are caught by the request middleware (which runs inside
Starlette's outermost error middleware) and rendered with
:func:`internal_error_response`, so they also carry the request ID.
"""

import logging
from http import HTTPStatus
from typing import cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError
from sqlalchemy.exc import InterfaceError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from worldnexus.api.responses import PROBLEM_MEDIA_TYPE, FieldError, ProblemDetails
from worldnexus.core.errors import AppError
from worldnexus.core.request_context import get_request_id

logger = logging.getLogger(__name__)

_MAX_ERRORS: int = 50
# Seconds a client should wait before retrying when a backing service is down.
DEPENDENCY_RETRY_AFTER_SECONDS: int = 30
_MAX_MESSAGE_LENGTH: int = 500


def _code_for(status_code: int) -> str:
    try:
        return HTTPStatus(status_code).phrase.lower().replace(" ", "_").replace("-", "_")
    except ValueError:
        return "error"


def _title_for(status_code: int) -> str:
    try:
        return HTTPStatus(status_code).phrase
    except ValueError:
        return "Error"


def problem_response(
    *,
    status_code: int,
    path: str,
    title: str | None = None,
    detail: str | None = None,
    code: str | None = None,
    errors: list[FieldError] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Build an ``application/problem+json`` response."""
    problem = ProblemDetails(
        title=title or _title_for(status_code),
        status=status_code,
        detail=detail,
        instance=path,
        code=code or _code_for(status_code),
        request_id=get_request_id(),
        errors=errors,
    )
    return JSONResponse(
        problem.model_dump(mode="json", exclude_none=True),
        status_code=status_code,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=headers,
    )


def internal_error_response(path: str) -> JSONResponse:
    """A 500 problem that reveals nothing about the failure."""
    return problem_response(status_code=500, path=path, detail="An unexpected error occurred.")


async def _handle_http_exception(request: Request, exc: Exception) -> JSONResponse:
    exc = cast(StarletteHTTPException, exc)  # registered for this type only
    detail: str | None = exc.detail if isinstance(exc.detail, str) else None
    # Don't echo Starlette's default detail ("Not Found") when it repeats the title.
    if detail == _title_for(exc.status_code):
        detail = None
    return problem_response(
        status_code=exc.status_code,
        path=request.url.path,
        detail=detail,
        headers=dict(exc.headers) if exc.headers else None,
    )


async def _handle_validation_error(request: Request, exc: Exception) -> JSONResponse:
    exc = cast(RequestValidationError, exc)  # registered for this type only
    errors = [
        FieldError(
            location=[part for part in error.get("loc", ()) if isinstance(part, str | int)],
            message=str(error.get("msg", ""))[:_MAX_MESSAGE_LENGTH],
            type=str(error.get("type", "")),
        )
        for error in exc.errors()[:_MAX_ERRORS]
    ]
    return problem_response(
        status_code=422,
        path=request.url.path,
        detail="The request contains invalid values.",
        code="validation_error",
        errors=errors,
    )


async def _handle_app_error(request: Request, exc: Exception) -> JSONResponse:
    exc = cast(AppError, exc)  # registered for this type only
    if exc.status_code >= 500:
        logger.error("application error", exc_info=exc, extra={"fields": {"code": exc.code}})
    return problem_response(
        status_code=exc.status_code,
        path=request.url.path,
        title=exc.title,
        detail=exc.detail,
        code=exc.code,
        headers=exc.headers,
    )


def _dependency_unavailable(request: Request, *, code: str, detail: str) -> JSONResponse:
    return problem_response(
        status_code=503,
        path=request.url.path,
        detail=detail,
        code=code,
        headers={"Retry-After": str(DEPENDENCY_RETRY_AFTER_SECONDS)},
    )


async def _handle_database_unavailable(request: Request, exc: Exception) -> JSONResponse:
    # OperationalError/InterfaceError: the connection failed or broke (refused, reset,
    # timed out, server shut down), not a bad query. The driver message can name the
    # host, so only the exception type is logged and nothing is returned to the client.
    logger.error(
        "database unavailable",
        extra={"fields": {"error": type(getattr(exc, "orig", exc)).__name__}},
    )
    return _dependency_unavailable(
        request, code="database_unavailable", detail="The database is unavailable. Try again later."
    )


async def _handle_redis_unavailable(request: Request, exc: Exception) -> JSONResponse:
    logger.error("redis unavailable", extra={"fields": {"error": type(exc).__name__}})
    return _dependency_unavailable(
        request,
        code="cache_unavailable",
        detail="A backing service is unavailable. Try again later.",
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Install the Problem Details handlers on ``app``."""
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(AppError, _handle_app_error)
    # A backing service that is down is a 503 with Retry-After, not an anonymous 500.
    app.add_exception_handler(OperationalError, _handle_database_unavailable)
    app.add_exception_handler(InterfaceError, _handle_database_unavailable)
    app.add_exception_handler(RedisConnectionError, _handle_redis_unavailable)
    app.add_exception_handler(RedisTimeoutError, _handle_redis_unavailable)
