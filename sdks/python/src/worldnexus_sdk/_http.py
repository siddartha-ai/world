"""HTTP core: one ``GET`` with retries, a size limit and Problem Details errors."""

import json
import os
import random
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from typing import Any, Final, NoReturn
from urllib.parse import urlsplit

import httpx2

from worldnexus_sdk import __version__
from worldnexus_sdk.errors import (
    ApiConnectionError,
    ApiError,
    ConfigurationError,
    RateLimitError,
    error_for_status,
)

API_PREFIX: Final = "/api/v1"
DEFAULT_API_URL: Final = "http://localhost:8000"
RETRY_STATUSES: Final = frozenset({429, 502, 503, 504})
MAX_RESPONSE_BYTES: Final = 20 * 1024 * 1024

QueryValue = str | int | float | bool | Sequence[str]


@dataclass(frozen=True, slots=True)
class Envelope:
    # Any: the API's `data` member, whose shape depends on the endpoint.
    data: Any
    request_id: str | None


def normalize_api_url(value: str) -> str:
    """Validate a WorldNexus base URL (scheme and host only, optional path prefix)."""
    url = value.strip().rstrip("/")
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        msg = f"API URL must be an http(s) URL, got {value!r}"
        raise ConfigurationError(msg)
    if parts.username or parts.password:
        msg = "API URL must not contain credentials; pass the API key separately"
        raise ConfigurationError(msg)
    if parts.query or parts.fragment:
        msg = "API URL must not have a query or fragment"
        raise ConfigurationError(msg)
    if parts.path.endswith(API_PREFIX):
        url = url[: -len(API_PREFIX)]
    return url


def _retry_after(response: httpx2.Response) -> float | None:
    header = response.headers.get("Retry-After", "").strip()
    if not header:
        return None
    if header.isdigit():
        return float(header)
    try:
        moment = parsedate_to_datetime(header)
    except (TypeError, ValueError):
        return None
    return max(0.0, moment.timestamp() - time.time())


def _raise_for(response: httpx2.Response, body: bytes) -> NoReturn:
    try:
        problem = json.loads(body)
    except ValueError:
        problem = None
    fields: dict[str, Any] = {}
    if isinstance(problem, dict):
        errors = problem.get("errors")
        fields = {
            "code": _text(problem.get("code")),
            "title": _text(problem.get("title")),
            "detail": _text(problem.get("detail")),
            "request_id": _text(problem.get("request_id")),
            "errors": [e for e in errors if isinstance(e, dict)]
            if isinstance(errors, list)
            else None,
        }
    if not fields.get("request_id"):
        fields["request_id"] = _text(response.headers.get("X-Request-ID"))
    error_class = error_for_status(response.status_code)
    if error_class is RateLimitError:
        raise RateLimitError(response.status_code, retry_after=_retry_after(response), **fields)
    raise error_class(response.status_code, **fields)


def _text(value: object, limit: int = 1000) -> str | None:
    return str(value)[:limit] if value is not None else None


class HttpCore:
    """Shared by the client: holds the httpx2 client and the retry policy."""

    def __init__(
        self,
        api_url: str | None,
        api_key: str | None,
        *,
        timeout: float,
        max_retries: int,
        max_retry_wait: float,
        transport: httpx2.BaseTransport | None,
        sleep: Callable[[float], None],
    ) -> None:
        if timeout <= 0:
            raise ConfigurationError("timeout must be positive")
        if max_retries < 0:
            raise ConfigurationError("max_retries must not be negative")
        self.api_url = normalize_api_url(
            api_url or os.environ.get("WORLDNEXUS_API_URL") or DEFAULT_API_URL
        )
        key = api_key if api_key is not None else os.environ.get("WORLDNEXUS_API_KEY", "")
        headers = {
            "User-Agent": f"worldnexus-sdk-python/{__version__}",
            "Accept": "application/json",
        }
        if key.strip():
            headers["X-API-Key"] = key.strip()
        self.has_api_key = "X-API-Key" in headers
        self.max_retries = max_retries
        self.max_retry_wait = max_retry_wait
        self._sleep = sleep
        self._client = httpx2.Client(
            base_url=self.api_url,
            headers=headers,
            timeout=httpx2.Timeout(timeout),
            follow_redirects=False,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def get(self, path: str, params: Mapping[str, QueryValue | None] | None = None) -> Envelope:
        query: list[tuple[str, str | int | float | bool | None]] = []
        for name, value in (params or {}).items():
            if value is None:
                continue
            items: Sequence[str | int | float | bool] = (
                value if isinstance(value, list | tuple) else [value]  # type: ignore[list-item]
            )
            query.extend((name, _query_text(item)) for item in items)
        attempt = 0
        while True:
            try:
                with self._client.stream("GET", API_PREFIX + path, params=query) as response:
                    body = _read_limited(response)
            except httpx2.TimeoutException as exc:
                failure: WorldNexusFailure = ApiConnectionError(
                    f"WorldNexus at {self.api_url} timed out"
                )
                failure.__cause__ = exc
                delay = None
            except httpx2.TransportError as exc:
                failure = ApiConnectionError(f"Could not reach WorldNexus at {self.api_url}: {exc}")
                failure.__cause__ = exc
                delay = None
            else:
                if response.status_code < 300:
                    return _parse(body)
                if response.status_code not in RETRY_STATUSES or attempt >= self.max_retries:
                    if 300 <= response.status_code < 400:
                        location = _text(response.headers.get("Location", ""), 200)
                        msg = f"WorldNexus redirected to {location!r}; check the API URL"
                        raise ApiConnectionError(msg)
                    _raise_for(response, body)
                failure = ApiError(response.status_code)
                delay = _retry_after(response)
            if attempt >= self.max_retries:
                raise failure
            self._sleep(self._backoff(attempt, delay))
            attempt += 1

    def _backoff(self, attempt: int, retry_after: float | None) -> float:
        if retry_after is not None:
            return min(retry_after, self.max_retry_wait)
        base: float = min(0.5 * 2**attempt, self.max_retry_wait)
        return base * (0.5 + random.random() / 2)  # noqa: S311 - jitter, not security


WorldNexusFailure = ApiConnectionError | ApiError


def _query_text(value: str | int | float | bool) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _read_limited(response: httpx2.Response) -> bytes:
    declared = response.headers.get("Content-Length", "")
    if declared.isdigit() and int(declared) > MAX_RESPONSE_BYTES:
        raise ApiConnectionError("The API response is larger than the SDK accepts")
    chunks: list[bytes] = []
    size = 0
    for chunk in response.iter_bytes():
        size += len(chunk)
        if size > MAX_RESPONSE_BYTES:
            raise ApiConnectionError("The API response is larger than the SDK accepts")
        chunks.append(chunk)
    return b"".join(chunks)


def _parse(body: bytes) -> Envelope:
    try:
        document = json.loads(body)
    except ValueError as exc:
        msg = "The API returned something that is not JSON; is the URL a WorldNexus API?"
        raise ApiConnectionError(msg) from exc
    if not isinstance(document, dict) or "data" not in document:
        raise ApiConnectionError("The API returned an unexpected document")
    meta = document.get("meta")
    request_id = meta.get("request_id") if isinstance(meta, dict) else None
    return Envelope(data=document["data"], request_id=_text(request_id, 128))
