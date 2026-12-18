"""The provider HTTP client: auth, allowlist, timeouts, retries, budgets and limits.

All responses come from ``httpx2.MockTransport``; nothing leaves the process.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta

import httpx2
import pytest

from tests.fixtures.mock_providers import (
    FEED_URL,
    MockKeyedProvider,
    MockOpenProvider,
    json_response,
)
from tests.unit.providers.conftest import Harness
from worldnexus.core.logging import configure_logging
from worldnexus.core.settings import LogLevel
from worldnexus.modules.sources import (
    HostNotAllowedError,
    InvalidResponseError,
    ProviderAuthError,
    ProviderConnectionError,
    ProviderHTTPError,
    ProviderNotConfiguredError,
    ProviderRateLimitedError,
    ProviderTimeoutError,
    ResponseTooLargeError,
    build_provider,
    load_provider_config,
)
from worldnexus.modules.sources.providers.http import (
    ProviderHttpClient,
    parse_retry_after,
    safe_url,
)

pytestmark = pytest.mark.anyio

FAKE_API_KEY = "placeholder-secret-0123456789"


def _ok(_: httpx2.Request) -> httpx2.Response:
    return json_response({"items": []})


async def test_get_json_sends_a_user_agent_and_decodes(harness: Harness) -> None:
    async with harness.build(MockOpenProvider, _ok) as provider:
        assert await provider.http.get_json(FEED_URL, params={"limit": 5}) == {"items": []}

    (request,) = harness.requests
    assert request.url.params["limit"] == "5"
    assert request.headers["user-agent"].startswith("WorldNexus/")


@pytest.mark.parametrize(
    "url",
    [
        "http://feed.example.org/v1/items",  # not HTTPS
        "https://evil.example.com/v1/items",  # not allowlisted
        "https://feed.example.org.evil.example.com/",  # suffix trick
        "https://user:pass@feed.example.org/",  # embedded credentials
    ],
)
async def test_urls_outside_the_allowlist_are_refused_before_sending(
    harness: Harness, url: str
) -> None:
    async with harness.build(MockOpenProvider, _ok) as provider:
        with pytest.raises(HostNotAllowedError):
            await provider.http.get_json(url)
    assert harness.requests == []


async def test_redirects_are_followed_only_to_allowed_hosts(harness: Harness) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.host == "feed.example.org":
            return httpx2.Response(
                302, headers={"location": "https://mirror.example.org/items?p=2"}
            )
        return json_response({"items": [], "host": request.url.host})

    async with harness.build(MockOpenProvider, handler) as provider:
        body = await provider.http.get_json(FEED_URL)
    assert body == {"items": [], "host": "mirror.example.org"}

    def evil(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(302, headers={"location": "https://evil.example.com/"})

    async with harness.build(MockOpenProvider, evil) as provider:
        with pytest.raises(HostNotAllowedError):
            await provider.http.get_json(FEED_URL)


async def test_api_key_header_is_sent_from_the_environment(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_FIXTURE_KEYED_API_KEY", FAKE_API_KEY)
    async with harness.build(MockKeyedProvider, _ok) as provider:
        await provider.http.get_json(FEED_URL)
    assert harness.requests[0].headers["x-api-key"] == FAKE_API_KEY


@pytest.mark.parametrize(
    ("auth", "check"),
    [
        ({"kind": "api_key_query", "name": "k"}, lambda r: r.url.params["k"] == FAKE_API_KEY),
        ({"kind": "bearer"}, lambda r: r.headers["authorization"] == f"Bearer {FAKE_API_KEY}"),
    ],
)
async def test_other_auth_kinds(
    harness: Harness,
    monkeypatch: pytest.MonkeyPatch,
    auth: dict[str, str],
    check: Callable[[httpx2.Request], bool],
) -> None:
    metadata = MockOpenProvider.metadata.model_validate(
        {**MockOpenProvider.metadata.model_dump(), "auth": auth}
    )

    class Variant(MockOpenProvider):
        pass

    Variant.metadata = metadata
    monkeypatch.setenv("PROVIDER_FIXTURE_OPEN_API_KEY", FAKE_API_KEY)
    async with harness.build(Variant, _ok) as provider:
        await provider.http.get_json(FEED_URL)
    assert check(harness.requests[0])


async def test_missing_required_key_is_refused_without_a_request(harness: Harness) -> None:
    async with harness.build(MockKeyedProvider, _ok) as provider:
        with pytest.raises(ProviderNotConfiguredError, match="PROVIDER_FIXTURE_KEYED_API_KEY"):
            await provider.http.get_json(FEED_URL)
    assert harness.requests == []


async def test_logs_never_contain_credentials_or_query_strings(
    harness: Harness, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    metadata = MockOpenProvider.metadata.model_validate(
        {**MockOpenProvider.metadata.model_dump(), "auth": {"kind": "api_key_query", "name": "k"}}
    )

    class QueryKeyed(MockOpenProvider):
        pass

    QueryKeyed.metadata = metadata
    monkeypatch.setenv("PROVIDER_FIXTURE_OPEN_API_KEY", FAKE_API_KEY)
    responses = iter([httpx2.Response(500), json_response({"items": []})])
    # The application's own logging setup, at its most verbose.
    configure_logging(LogLevel.DEBUG)
    caplog.set_level(logging.DEBUG, logger="worldnexus.providers")

    async with harness.build(QueryKeyed, lambda _: next(responses)) as provider:
        await provider.http.get_json(FEED_URL, params={"q": "private-search"})

    text = "\n".join(f"{r.getMessage()} {getattr(r, 'fields', '')}" for r in caplog.records)
    assert caplog.records
    assert FAKE_API_KEY not in text
    assert "private-search" not in text
    assert "https://feed.example.org/v1/items" in text


async def test_server_errors_are_retried_with_exponential_backoff(harness: Harness) -> None:
    responses = iter([httpx2.Response(503), httpx2.Response(502), json_response({"items": []})])
    async with harness.build(MockOpenProvider, lambda _: next(responses)) as provider:
        assert await provider.http.get_json(FEED_URL) == {"items": []}

    assert len(harness.requests) == 3
    # Full jitter: each delay is in [0, base * 2^attempt].
    assert len(harness.clock.sleeps) == 2
    assert 0 <= harness.clock.sleeps[0] <= 1.0
    assert 0 <= harness.clock.sleeps[1] <= 2.0


async def test_backoff_doubles_up_to_the_maximum(harness: Harness) -> None:
    config = load_provider_config(MockOpenProvider, harness.settings)
    client = ProviderHttpClient(
        MockOpenProvider.metadata, config, limiter=harness.limiter, jitter=lambda: 1.0
    )
    try:
        delays = [client._backoff(attempt) for attempt in range(8)]
    finally:
        await client.aclose()
    assert delays == [1, 2, 4, 8, 16, 32, 60, 60]


async def test_retries_stop_after_max_retries(harness: Harness) -> None:
    async with harness.build(MockOpenProvider, lambda _: httpx2.Response(500)) as provider:
        with pytest.raises(ProviderHTTPError) as raised:
            await provider.http.get_json(FEED_URL)
    assert raised.value.status_code == 500
    assert len(harness.requests) == 1 + harness.settings.providers_default_max_retries


@pytest.mark.parametrize("status", [400, 404, 410, 422])
async def test_client_errors_are_not_retried(harness: Harness, status: int) -> None:
    async with harness.build(MockOpenProvider, lambda _: httpx2.Response(status)) as provider:
        with pytest.raises(ProviderHTTPError):
            await provider.http.get_json(FEED_URL)
    assert len(harness.requests) == 1


@pytest.mark.parametrize("status", [401, 403])
async def test_auth_failures_are_reported_and_not_retried(
    harness: Harness, monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    monkeypatch.setenv("PROVIDER_FIXTURE_KEYED_API_KEY", FAKE_API_KEY)
    async with harness.build(MockKeyedProvider, lambda _: httpx2.Response(status)) as provider:
        with pytest.raises(ProviderAuthError, match="PROVIDER_FIXTURE_KEYED_API_KEY") as raised:
            await provider.http.get_json(FEED_URL)
    assert FAKE_API_KEY not in str(raised.value)
    assert len(harness.requests) == 1


async def test_429_retry_after_is_honoured_and_shared_through_the_limiter(harness: Harness) -> None:
    responses = iter(
        [httpx2.Response(429, headers={"retry-after": "7"}), json_response({"items": []})]
    )
    async with harness.build(MockOpenProvider, lambda _: next(responses)) as provider:
        assert await provider.http.get_json(FEED_URL) == {"items": []}
    assert harness.clock.sleeps == [7.0]


async def test_429_with_a_long_retry_after_gives_up(harness: Harness) -> None:
    async with harness.build(
        MockOpenProvider, lambda _: httpx2.Response(429, headers={"retry-after": "3600"})
    ) as provider:
        with pytest.raises(ProviderRateLimitedError) as raised:
            await provider.http.get_json(FEED_URL)
    assert raised.value.local_budget is False
    assert raised.value.retry_after_seconds == 3600
    assert len(harness.requests) == 1
    assert await harness.limiter.cooldown_until("fixture-open") is not None


async def test_503_retry_after_is_used_as_the_delay(harness: Harness) -> None:
    responses = iter(
        [httpx2.Response(503, headers={"retry-after": "4"}), json_response({"items": []})]
    )
    async with harness.build(MockOpenProvider, lambda _: next(responses)) as provider:
        await provider.http.get_json(FEED_URL)
    assert harness.clock.sleeps == [4.0]


async def test_request_budget_waits_for_the_next_window(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_FIXTURE_KEYED_API_KEY", FAKE_API_KEY)
    harness.settings = harness.settings.model_copy(
        update={"providers_rate_limit_max_wait_seconds": 120.0}
    )
    # Budget is 2 per minute: the third request waits for the next minute.
    async with harness.build(MockKeyedProvider, _ok) as provider:
        for _ in range(3):
            await provider.http.get_json(FEED_URL)
    assert len(harness.requests) == 3
    assert len(harness.clock.sleeps) == 1
    assert 0 < harness.clock.sleeps[0] <= 60


async def test_daily_quota_is_never_exceeded(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_FIXTURE_KEYED_API_KEY", FAKE_API_KEY)
    harness.settings = harness.settings.model_copy(
        update={"providers_rate_limit_max_wait_seconds": 120.0}
    )
    async with harness.build(MockKeyedProvider, _ok) as provider:
        for _ in range(5):
            await provider.http.get_json(FEED_URL)
        with pytest.raises(ProviderRateLimitedError) as raised:
            await provider.http.get_json(FEED_URL)
    assert raised.value.local_budget is True
    assert raised.value.retry_after_seconds is not None
    assert raised.value.retry_after_seconds > 120
    assert len(harness.requests) == 5  # the sixth was never sent


async def test_transport_timeouts_are_retried_then_reported(harness: Harness) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("slow", request=request)

    async with harness.build(MockOpenProvider, handler) as provider:
        with pytest.raises(ProviderTimeoutError):
            await provider.http.get_json(FEED_URL)
    assert len(harness.requests) == 1 + harness.settings.providers_default_max_retries


async def test_the_timeout_covers_the_whole_attempt(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_FIXTURE_OPEN_TIMEOUT_SECONDS", "0.05")
    monkeypatch.setenv("PROVIDER_FIXTURE_OPEN_MAX_RETRIES", "0")

    class SlowTransport(httpx2.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
            await asyncio.sleep(1)
            return httpx2.Response(200)

    provider = build_provider(
        MockOpenProvider,
        settings=harness.settings,
        limiter=harness.limiter,
        health=harness.health,
        transport=SlowTransport(),
    )
    async with provider:
        with pytest.raises(ProviderTimeoutError, match=r"0\.05s"):
            await provider.http.get_json(FEED_URL)


async def test_connection_errors_are_retried_then_reported(harness: Harness) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("refused", request=request)

    async with harness.build(MockOpenProvider, handler) as provider:
        with pytest.raises(ProviderConnectionError):
            await provider.http.get_json(FEED_URL)


async def test_oversized_responses_are_refused(harness: Harness) -> None:
    harness.settings = harness.settings.model_copy(update={"providers_max_response_bytes": 100})
    async with harness.build(
        MockOpenProvider, lambda _: httpx2.Response(200, content=b"x" * 101)
    ) as provider:
        with pytest.raises(ResponseTooLargeError):
            await provider.http.get_json(FEED_URL)

    async def chunks() -> AsyncIterator[bytes]:
        for _ in range(20):
            yield b"0123456789"

    async with harness.build(
        MockOpenProvider,
        lambda _: httpx2.Response(200, content=chunks()),  # no content-length
    ) as provider:
        with pytest.raises(ResponseTooLargeError):
            await provider.http.get_json(FEED_URL)


async def test_invalid_json_is_an_invalid_response(harness: Harness) -> None:
    async with harness.build(
        MockOpenProvider, lambda _: httpx2.Response(200, content=b"<html>")
    ) as provider:
        with pytest.raises(InvalidResponseError):
            await provider.http.get_json(FEED_URL)


async def test_schema_mismatch_lists_issues_without_echoing_values(harness: Harness) -> None:
    from tests.fixtures.mock_providers import MockFeed

    async with harness.build(
        MockOpenProvider, lambda _: json_response({"items": "secret-looking-value"})
    ) as provider:
        with pytest.raises(InvalidResponseError) as raised:
            await provider.http.get_model(FEED_URL, MockFeed)
    issues = raised.value.issues
    assert [issue.field for issue in issues] == ["items"]
    assert "secret-looking-value" not in str([i.model_dump() for i in issues])


def test_parse_retry_after() -> None:
    now = datetime(2026, 1, 20, 12, 0, tzinfo=UTC)
    assert parse_retry_after("30", now) == 30.0
    assert parse_retry_after(None, now) is None
    assert parse_retry_after("soon", now) is None
    later = now + timedelta(seconds=90)
    assert parse_retry_after(later.strftime("%a, %d %b %Y %H:%M:%S GMT"), now) == 90.0
    assert parse_retry_after("Tue, 20 Jan 2026 11:00:00 GMT", now) == 0.0


def test_safe_url_drops_query_and_userinfo() -> None:
    assert safe_url("https://u:p@feed.example.org/a?key=s#f") == "https://feed.example.org/a"
