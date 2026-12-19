"""Centralized exception handling: every error becomes a Problem Details body.

Handlers registered here cover HTTP errors raised by routing and FastAPI,
request validation errors and :class:`~worldnexus.core.errors.AppError`.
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
from starlette.exceptions import HTTPException as StarletteHTTPException

from worldnexus.api.responses import PROBLEM_MEDIA_TYPE, FieldError, ProblemDetails
from worldnexus.core.errors import AppError
from worldnexus.core.request_context import get_request_id

logger = logging.getLogger(__name__)

_MAX_ERRORS: int = 50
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


def register_exception_handlers(app: FastAPI) -> None:
    """Install the Problem Details handlers on ``app``."""
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(AppError, _handle_app_error)
