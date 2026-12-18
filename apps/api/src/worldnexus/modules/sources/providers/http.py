"""The HTTP client every provider uses (ADR-0019, ARCHITECTURE.md §7.2).

One client per provider instance. Each request:

1. must be HTTPS to a host in the provider's ``allowed_hosts`` (redirects too);
2. gets the provider's credential from the environment, as its metadata says;
3. waits for, or is refused by, the provider's shared request budget;
4. is bounded by a timeout covering the whole attempt, body included, and by
   a maximum response size;
5. is retried on timeouts, connection errors, 408/425/429/5xx with
   exponential backoff and full jitter, honouring ``Retry-After``;
6. is logged as structured JSON without query strings, headers or bodies,
   so credentials never reach the logs.
"""

import asyncio
import json
import logging
import random
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Final, Self
from urllib.parse import urljoin, urlsplit

import httpx2
from pydantic import BaseModel, ValidationError

from worldnexus import __version__
from worldnexus.modules.sources.providers.config import ProviderConfig
from worldnexus.modules.sources.providers.errors import (
    HostNotAllowedError,
    InvalidResponseError,
    ProviderAuthError,
    ProviderConnectionError,
    ProviderError,
    ProviderHTTPError,
    ProviderNotConfiguredError,
    ProviderRateLimitedError,
    ProviderTimeoutError,
    ResponseIssue,
    ResponseTooLargeError,
)
from worldnexus.modules.sources.providers.metadata import AuthKind, ProviderMetadata
from worldnexus.modules.sources.providers.ratelimit import RateLimiter

logger = logging.getLogger("worldnexus.providers")

USER_AGENT: Final = f"WorldNexus/{__version__} (+https://github.com/siddartha-ai/world)"
_MAX_REDIRECTS: Final = 5
_REDIRECT_STATUSES: Final = frozenset({301, 302, 303, 307, 308})
_MAX_ISSUES: Final = 50

Sleep = Callable[[float], Awaitable[None]]
Params = Mapping[str, str | int | float | bool]


@dataclass(frozen=True, slots=True)
class ProviderResponse:
    status_code: int
    headers: httpx2.Headers
    content: bytes
    url: str


def safe_url(url: str) -> str:
    """``scheme://host/path`` only: query strings can carry API keys."""
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.hostname or ''}{parts.path}"


def parse_retry_after(value: str | None, now: datetime) -> float | None:
    """Seconds to wait from a ``Retry-After`` header (delta-seconds or HTTP date)."""
    if value is None:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - now).total_seconds())


def response_issues(error: ValidationError) -> list[ResponseIssue]:
    """Flatten a Pydantic error into issues. Input values are never echoed."""
    return [
        ResponseIssue(
            field=".".join(str(part) for part in item["loc"]) or "<response>",
            code=item["type"],
            message=item["msg"][:300],
        )
        for item in error.errors(include_input=False, include_url=False)[:_MAX_ISSUES]
    ]


def validate_payload[M: BaseModel](provider: str, model: type[M], data: object) -> M:
    """Validate decoded response data against the provider's documented shape."""
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise InvalidResponseError(
            provider,
            f"response does not match {model.__name__} ({exc.error_count()} problems)",
            issues=response_issues(exc),
        ) from exc


class ProviderHttpClient:
    """Async HTTP for one provider. Use as an async context manager, or call :meth:`aclose`."""

    def __init__(
        self,
        metadata: ProviderMetadata,
        config: ProviderConfig,
        *,
        limiter: RateLimiter,
        transport: httpx2.AsyncBaseTransport | None = None,
        sleep: Sleep = asyncio.sleep,
        jitter: Callable[[], float] = random.random,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._metadata = metadata
        self._config = config
        self._limiter = limiter
        self._sleep = sleep
        self._jitter = jitter
        self._now = now
        self._client = httpx2.AsyncClient(
            transport=transport,
            timeout=httpx2.Timeout(config.timeout_seconds),
            follow_redirects=False,  # followed by hand, so every hop is allowlist-checked
            headers={"User-Agent": USER_AGENT},
        )

    @property
    def provider(self) -> str:
        return self._metadata.slug

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    # -- public API -----------------------------------------------------

    async def get_json(
        self,
        url: str,
        *,
        params: Params | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> object:
        """GET ``url`` and decode its JSON body."""
        response = await self.request("GET", url, params=params, headers=headers)
        try:
            return json.loads(response.content)
        except (ValueError, UnicodeDecodeError) as exc:
            raise InvalidResponseError(self.provider, "response body is not valid JSON") from exc

    async def get_model[M: BaseModel](
        self,
        url: str,
        model: type[M],
        *,
        params: Params | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> M:
        """GET ``url``, decode JSON and validate it against ``model``."""
        data = await self.get_json(url, params=params, headers=headers)
        return validate_payload(self.provider, model, data)

    async def request(
        self,
        method: str,
        url: str,
        *,
        params: Params | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: object = None,
    ) -> ProviderResponse:
        """Send one logical request, with budget, retries and backoff. 2xx or raises."""
        self._check_url(url)
        query = {key: str(value) for key, value in (params or {}).items()}
        request_headers = dict(headers or {})
        self._apply_auth(query, request_headers)

        attempt = 0
        while True:
            await self._take_budget()
            started = time.perf_counter()
            retry_after: float | None = None
            try:
                response = await self._send(method, url, query, request_headers, json_body)
            except ProviderError as exc:
                error: ProviderError = exc
            else:
                if 200 <= response.status_code < 300:
                    self._log(
                        logging.INFO,
                        "provider request succeeded",
                        method,
                        url,
                        started,
                        attempt=attempt,
                        status=response.status_code,
                    )
                    return response
                retry_after = parse_retry_after(response.headers.get("retry-after"), self._now())
                error = await self._error_for(response, retry_after)

            retryable = (
                error.retryable
                or isinstance(error, ProviderRateLimitedError)
                or (isinstance(error, ProviderHTTPError) and error.retryable_status)
            )
            too_long = (
                retry_after is not None and retry_after > self._config.rate_limit_max_wait_seconds
            )
            if not retryable or too_long or attempt >= self._config.max_retries:
                self._log(
                    logging.WARNING,
                    "provider request failed",
                    method,
                    url,
                    started,
                    attempt=attempt,
                    error=error,
                )
                raise error
            if isinstance(error, ProviderRateLimitedError):
                # The cooldown set in _error_for makes _take_budget wait for it.
                delay = 0.0
            elif retry_after is not None:
                delay = retry_after
            else:
                delay = self._backoff(attempt)
            self._log(
                logging.INFO,
                "provider request will be retried",
                method,
                url,
                started,
                attempt=attempt,
                error=error,
                delay_seconds=round(delay, 3),
            )
            if delay > 0:
                await self._sleep(delay)
            attempt += 1

    # -- internals ------------------------------------------------------

    def _check_url(self, url: str) -> None:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        if parts.scheme != "https" or host not in self._metadata.allowed_hosts:
            raise HostNotAllowedError(
                self.provider, f"refusing {parts.scheme}://{host}: not an allowed HTTPS host"
            )
        if parts.username or parts.password:
            raise HostNotAllowedError(self.provider, "refusing a URL with embedded credentials")

    def _apply_auth(self, query: dict[str, str], headers: dict[str, str]) -> None:
        auth = self._metadata.auth
        key = self._config.api_key
        if not auth.uses_credentials:
            return
        if key is None:
            if auth.required:
                raise ProviderNotConfiguredError(
                    self.provider, f"set {self._metadata.env_prefix}API_KEY to call this provider"
                )
            return
        secret = key.get_secret_value()
        match auth.kind:
            case AuthKind.API_KEY_HEADER:
                headers[auth.name or ""] = secret
            case AuthKind.API_KEY_QUERY:
                query[auth.name or ""] = secret
            case AuthKind.BEARER:
                headers["Authorization"] = f"Bearer {secret}"
            case AuthKind.NONE:  # pragma: no cover - returned above
                pass

    async def _take_budget(self) -> None:
        waited = 0.0
        while True:
            wait = await self._limiter.acquire(self.provider, self._config.rate_limits)
            if wait <= 0:
                return
            if waited + wait > self._config.rate_limit_max_wait_seconds:
                raise ProviderRateLimitedError(
                    self.provider,
                    f"request budget exhausted; next slot in {wait:.0f}s",
                    retry_after_seconds=wait,
                    local_budget=True,
                )
            await self._sleep(wait)
            waited += wait

    def _backoff(self, attempt: int) -> float:
        """Exponential backoff with full jitter: uniform in [0, min(max, base * 2^attempt)]."""
        ceiling = min(
            self._config.backoff_max_seconds, self._config.backoff_base_seconds * (2**attempt)
        )
        return self._jitter() * ceiling

    async def _error_for(
        self, response: ProviderResponse, retry_after: float | None
    ) -> ProviderError:
        status = response.status_code
        if status == 429:
            cooldown = retry_after if retry_after is not None else self._config.backoff_base_seconds
            await self._limiter.cool_down(self.provider, cooldown)
            return ProviderRateLimitedError(
                self.provider,
                "provider answered 429 Too Many Requests",
                retry_after_seconds=retry_after,
                local_budget=False,
            )
        if status in {401, 403}:
            return ProviderAuthError(
                self.provider,
                f"provider refused the credential (HTTP {status}); check "
                f"{self._metadata.env_prefix}API_KEY and your plan",
                status_code=status,
            )
        return ProviderHTTPError(
            self.provider, f"provider answered HTTP {status}", status_code=status
        )

    async def _send(
        self,
        method: str,
        url: str,
        query: dict[str, str],
        headers: dict[str, str],
        json_body: object,
    ) -> ProviderResponse:
        try:
            async with asyncio.timeout(self._config.timeout_seconds):
                current_url, current_method, current_query = url, method, query
                for _ in range(_MAX_REDIRECTS + 1):
                    response = await self._send_one(
                        current_method, current_url, current_query, headers, json_body
                    )
                    location = response.headers.get("location")
                    if response.status_code not in _REDIRECT_STATUSES or not location:
                        return response
                    current_url = urljoin(current_url, location)
                    self._check_url(current_url)
                    current_query = {}  # the Location already carries its own query
                    if response.status_code == 303:
                        current_method, json_body = "GET", None
                raise ProviderHTTPError(
                    self.provider, "too many redirects", status_code=response.status_code
                )
        except TimeoutError as exc:
            raise ProviderTimeoutError(
                self.provider, f"no complete response within {self._config.timeout_seconds:g}s"
            ) from exc

    async def _send_one(
        self,
        method: str,
        url: str,
        query: dict[str, str],
        headers: dict[str, str],
        json_body: object,
    ) -> ProviderResponse:
        limit = self._config.max_response_bytes
        try:
            async with self._client.stream(
                method,
                url,
                params=query or None,
                headers=headers,
                json=json_body,
            ) as response:
                declared = response.headers.get("content-length")
                if declared is not None and declared.isdigit() and int(declared) > limit:
                    raise ResponseTooLargeError(
                        self.provider, f"response declares {declared} bytes; limit is {limit}"
                    )
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > limit:
                        raise ResponseTooLargeError(
                            self.provider, f"response exceeded the {limit}-byte limit"
                        )
                return ProviderResponse(
                    status_code=response.status_code,
                    headers=response.headers,
                    content=bytes(body),
                    url=str(response.url),
                )
        except httpx2.TimeoutException as exc:
            raise ProviderTimeoutError(self.provider, type(exc).__name__) from exc
        except httpx2.TransportError as exc:
            raise ProviderConnectionError(self.provider, type(exc).__name__) from exc

    def _log(
        self,
        level: int,
        message: str,
        method: str,
        url: str,
        started: float,
        *,
        attempt: int,
        status: int | None = None,
        error: ProviderError | None = None,
        delay_seconds: float | None = None,
    ) -> None:
        fields: dict[str, object] = {
            "provider": self.provider,
            "method": method,
            "url": safe_url(url),
            "attempt": attempt + 1,
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
        }
        if status is not None:
            fields["status_code"] = status
        if error is not None:
            fields["error_code"] = error.code
            fields["error"] = error.message
            if isinstance(error, ProviderHTTPError):
                fields["status_code"] = error.status_code
        if delay_seconds is not None:
            fields["retry_in_seconds"] = delay_seconds
        logger.log(level, message, extra={"fields": fields})
