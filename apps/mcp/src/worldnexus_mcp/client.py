"""A small, read-only client for the WorldNexus public API.

Only ``GET`` requests to paths under ``/api/v1`` on the configured host. Every call
has a timeout and a response size limit; 429 and 5xx answers are retried a
couple of times with backoff (respecting ``Retry-After`` up to a few seconds).
API errors become :class:`ApiCallError` carrying the server's Problem Details
``code`` and a bounded message, never the API key.
"""

import asyncio
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

import httpx2

from worldnexus_mcp import __version__
from worldnexus_mcp.config import McpConfig

API_PREFIX: Final = "/api/v1"
_RETRY_STATUSES: Final = frozenset({429, 502, 503, 504})
_MAX_ATTEMPTS: Final = 3
_MAX_RETRY_AFTER: Final = 5.0
_MAX_MESSAGE: Final = 300
_SAFE_PATH: Final = re.compile(r"^/[A-Za-z0-9/_{}.:-]*$")

QueryValue = str | int | float | bool | Sequence[str]


class ApiCallError(Exception):
    """The API refused or could not answer. ``message`` is safe to show a model."""

    def __init__(self, message: str, *, status: int | None = None, code: str | None = None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


@dataclass(frozen=True, slots=True)
class ApiResponse:
    # Any: the API's JSON `data` member, whose shape depends on the endpoint.
    data: Any
    request_id: str | None


def _problem_message(response: httpx2.Response, body: bytes) -> tuple[str, str | None]:
    try:
        problem = json.loads(body)
    except ValueError:
        problem = None
    if isinstance(problem, dict):
        detail = problem.get("detail") or problem.get("title") or ""
        code = problem.get("code")
        return str(detail)[:_MAX_MESSAGE], str(code)[:64] if code else None
    return f"HTTP {response.status_code}", None


def _retry_delay(response: httpx2.Response | None, attempt: int) -> float:
    if response is not None:
        header = response.headers.get("Retry-After", "")
        if header.isdigit():
            return min(float(header), _MAX_RETRY_AFTER)
    return min(0.5 * 2**attempt, _MAX_RETRY_AFTER)


class WorldNexusClient:
    def __init__(self, config: McpConfig, *, transport: httpx2.AsyncBaseTransport | None = None):
        self._config = config
        headers = {"User-Agent": f"worldnexus-mcp/{__version__}", "Accept": "application/json"}
        if config.api_key is not None:
            headers["X-API-Key"] = config.api_key.get_secret_value()
        self._client = httpx2.AsyncClient(
            base_url=config.api_url,
            headers=headers,
            timeout=httpx2.Timeout(config.timeout_seconds),
            follow_redirects=False,
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def get(
        self, path: str, params: Mapping[str, QueryValue | None] | None = None
    ) -> ApiResponse:
        """GET ``/api/v1<path>`` and return its ``data`` member."""
        if not _SAFE_PATH.fullmatch(path) or ".." in path:
            msg = f"refusing unexpected API path {path!r}"
            raise ValueError(msg)
        query = [
            (name, item)
            for name, value in (params or {}).items()
            if value is not None
            for item in (value if isinstance(value, list | tuple) else [value])
        ]
        last_error = "The WorldNexus API did not answer."
        for attempt in range(_MAX_ATTEMPTS):
            response: httpx2.Response | None = None
            try:
                async with self._client.stream(
                    "GET", API_PREFIX + path, params=[(k, str(v)) for k, v in query]
                ) as response:
                    body = await self._read_limited(response)
            except httpx2.TimeoutException:
                last_error = "The WorldNexus API timed out."
            except httpx2.TransportError:
                last_error = "Could not reach the WorldNexus API (is WORLDNEXUS_API_URL right?)."
            else:
                if response.status_code < 400:
                    return self._parse(body)
                message, code = _problem_message(response, body)
                if response.status_code not in _RETRY_STATUSES:
                    raise ApiCallError(message, status=response.status_code, code=code)
                last_error = message
            if attempt + 1 < _MAX_ATTEMPTS:
                await asyncio.sleep(_retry_delay(response, attempt))
        raise ApiCallError(last_error)

    async def _read_limited(self, response: httpx2.Response) -> bytes:
        limit = self._config.max_response_bytes
        declared = response.headers.get("Content-Length", "")
        if declared.isdigit() and int(declared) > limit:
            raise ApiCallError("The API response is larger than this server accepts.")
        chunks: list[bytes] = []
        size = 0
        async for chunk in response.aiter_bytes():
            size += len(chunk)
            if size > limit:
                raise ApiCallError("The API response is larger than this server accepts.")
            chunks.append(chunk)
        return b"".join(chunks)

    @staticmethod
    def _parse(body: bytes) -> ApiResponse:
        try:
            document = json.loads(body)
        except ValueError as exc:
            raise ApiCallError("The API returned something that is not JSON.") from exc
        if not isinstance(document, dict) or "data" not in document:
            raise ApiCallError("The API returned an unexpected document.")
        meta = document.get("meta")
        request_id = meta.get("request_id") if isinstance(meta, dict) else None
        return ApiResponse(
            data=document["data"], request_id=str(request_id)[:128] if request_id else None
        )
