"""API response conventions (ADR-0016).

- Success: ``{"data": <payload>, "meta": {"request_id": "..."}}``.
- Error: RFC 9457 Problem Details as ``application/problem+json``, with the
  extension members ``code`` and ``request_id`` (ADR-0008).
"""

from typing import Any, Final

from pydantic import BaseModel, Field

from worldnexus.core.request_context import get_request_id

PROBLEM_MEDIA_TYPE: Final = "application/problem+json"


class ResponseMeta(BaseModel):
    """Metadata present on every successful response."""

    request_id: str | None = Field(
        description="Echoes the X-Request-ID response header; quote it when reporting problems."
    )


class ApiResponse[DataT](BaseModel):
    """Envelope for every successful response body."""

    data: DataT
    meta: ResponseMeta


def envelope[DataT](data: DataT) -> ApiResponse[DataT]:
    """Wrap a payload in the standard success envelope."""
    return ApiResponse[DataT](data=data, meta=ResponseMeta(request_id=get_request_id()))


class FieldError(BaseModel):
    """One invalid input value, reported in a 422 problem."""

    location: list[str | int] = Field(description='Where the value was, e.g. ["query", "limit"]')
    message: str
    type: str


class ProblemDetails(BaseModel):
    """RFC 9457 Problem Details body for every error response."""

    type: str = Field(default="about:blank", description="URI identifying the problem type")
    title: str
    status: int
    detail: str | None = None
    instance: str | None = Field(default=None, description="The request path")
    code: str = Field(description="Stable machine-readable error code")
    request_id: str | None = None
    errors: list[FieldError] | None = None


# OpenAPI documentation for error responses, attached to versioned routers.
# Any is the type FastAPI itself uses for this mapping.
PROBLEM_RESPONSES: Final[dict[int | str, dict[str, Any]]] = {
    "default": {
        "model": ProblemDetails,
        "description": "Error (RFC 9457 Problem Details)",
        "content": {PROBLEM_MEDIA_TYPE: {}},
    },
}
