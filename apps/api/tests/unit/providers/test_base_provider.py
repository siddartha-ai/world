"""BaseProvider.collect: validation, normalization, health and error reporting."""

import httpx2
import pytest

from tests.fixtures.mock_providers import (
    FEED_URL,
    MockKeyedProvider,
    MockObservation,
    MockOpenProvider,
    item,
    json_response,
)
from tests.unit.providers.conftest import Harness
from worldnexus.modules.sources import (
    FetchWindow,
    HealthStatus,
    InvalidResponseError,
    ProviderDisabledError,
    ProviderHTTPError,
    ProviderNotConfiguredError,
    ProviderRateLimitedError,
    RawRecord,
)
from worldnexus.modules.sources.providers.health import (
    DOWN_AFTER_FAILURES,
    HealthStoreUnavailableError,
    derive_status,
)

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def _enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PROVIDER_FIXTURE_OPEN_ENABLED", "true")


async def _status(harness: Harness, slug: str = "fixture-open") -> HealthStatus:
    record = (await harness.health.get_many([slug])).get(slug)
    return derive_status(
        enabled=True, credentials_missing=False, record=record, now=harness.clock.now()
    )


async def test_collect_validates_normalizes_and_records_health(harness: Harness) -> None:
    body = {
        "items": [
            item("fixture-1"),
            item("fixture-2", magnitude=None),  # cannot be normalized without guessing
            item("fixture-3", magnitude=42),  # fails the output model (magnitude <= 10)
            item("fixture-1"),  # duplicate id in one response
        ]
    }
    async with harness.build(MockOpenProvider, lambda _: json_response(body)) as provider:
        result = await provider.collect(FetchWindow())

    assert result.provider == "fixture-open"
    assert result.fetched_at == harness.clock.now()
    assert [r.external_id for r in result.records] == [
        "fixture-1",
        "fixture-2",
        "fixture-3",
        "fixture-1",
    ]
    assert [n.item for n in result.normalized] == [
        MockObservation(
            external_id="fixture-1",
            title="FIXTURE item fixture-1",
            magnitude=4.2,
            occurred_at=body["items"][0]["time"],
        )
    ]
    rejected = {(r.record.external_id, r.issues[0].code) for r in result.rejected}
    assert rejected == {
        ("fixture-2", "normalization_error"),
        ("fixture-3", "less_than_equal"),
        ("fixture-1", "duplicate_external_id"),
    }
    # The raw payload is kept exactly as published.
    assert result.records[0].payload == body["items"][0]
    assert await _status(harness) is HealthStatus.HEALTHY


async def test_window_is_passed_to_the_provider(harness: Harness) -> None:
    window = FetchWindow(start=harness.clock.now())
    async with harness.build(MockOpenProvider, lambda _: json_response({"items": []})) as p:
        await p.collect(window)
    assert harness.requests[0].url.params["since"] == window.start.isoformat()  # type: ignore[union-attr]


def test_window_must_be_ordered_and_zoned() -> None:
    with pytest.raises(ValueError, match="before its start"):
        FetchWindow(start="2026-01-02T00:00:00Z", end="2026-01-01T00:00:00Z")
    with pytest.raises(ValueError, match="timezone"):
        FetchWindow(start="2026-01-02T00:00:00")


async def test_disabled_providers_make_no_requests(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_FIXTURE_OPEN_ENABLED", "false")
    async with harness.build(MockOpenProvider, lambda _: json_response({"items": []})) as p:
        with pytest.raises(ProviderDisabledError, match="PROVIDER_FIXTURE_OPEN_ENABLED"):
            await p.collect(FetchWindow())
    assert harness.requests == []
    assert await harness.health.get_many(["fixture-open"]) == {}


async def test_keyed_provider_without_a_key_is_not_configured(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_FIXTURE_KEYED_ENABLED", "true")
    async with harness.build(MockKeyedProvider, lambda _: json_response({"items": []})) as p:
        with pytest.raises(ProviderNotConfiguredError):
            await p.collect(FetchWindow())
    assert harness.requests == []


async def test_invalid_responses_fail_the_fetch_and_count_against_health(harness: Harness) -> None:
    async with harness.build(MockOpenProvider, lambda _: json_response({"wrong": 1})) as p:
        with pytest.raises(InvalidResponseError):
            await p.collect(FetchWindow())
    record = (await harness.health.get_many(["fixture-open"]))["fixture-open"]
    assert record.last_error_code == "invalid_response"
    assert await _status(harness) is HealthStatus.DEGRADED


async def test_an_invalid_item_fails_the_whole_response(harness: Harness) -> None:
    body = {"items": [item("fixture-1"), {"id": "", "title": 3}]}
    async with harness.build(MockOpenProvider, lambda _: json_response(body)) as p:
        with pytest.raises(InvalidResponseError) as raised:
            await p.collect(FetchWindow())
    assert {issue.field for issue in raised.value.issues} >= {"id", "title", "time"}


async def test_repeated_failures_mark_the_provider_down_and_success_recovers(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_FIXTURE_OPEN_MAX_RETRIES", "0")
    async with harness.build(MockOpenProvider, lambda _: httpx2.Response(500)) as p:
        for _ in range(DOWN_AFTER_FAILURES):
            with pytest.raises(ProviderHTTPError):
                await p.collect(FetchWindow())
    assert await _status(harness) is HealthStatus.DOWN

    async with harness.build(MockOpenProvider, lambda _: json_response({"items": []})) as p:
        await p.collect(FetchWindow())
    assert await _status(harness) is HealthStatus.HEALTHY


async def test_provider_429_marks_the_provider_rate_limited(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_FIXTURE_OPEN_MAX_RETRIES", "0")
    response = httpx2.Response(429, headers={"retry-after": "600"})
    async with harness.build(MockOpenProvider, lambda _: response) as p:
        with pytest.raises(ProviderRateLimitedError):
            await p.collect(FetchWindow())
    assert await _status(harness) is HealthStatus.RATE_LIMITED
    record = (await harness.health.get_many(["fixture-open"]))["fixture-open"]
    assert record.consecutive_failures == 0  # being told to slow down is not an outage


async def test_own_budget_exhaustion_is_not_recorded_as_provider_health(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_FIXTURE_OPEN_RATE_LIMITS", "1/3600")
    async with harness.build(MockOpenProvider, lambda _: json_response({"items": []})) as p:
        await p.collect(FetchWindow())
        with pytest.raises(ProviderRateLimitedError) as raised:
            await p.collect(FetchWindow())
    assert raised.value.local_budget is True
    assert await _status(harness) is HealthStatus.HEALTHY
    assert len(harness.requests) == 1


async def test_bugs_in_provider_code_are_recorded_and_raised(harness: Harness) -> None:
    class Broken(MockOpenProvider):
        async def fetch(self, window: FetchWindow) -> list[RawRecord]:
            raise KeyError("oops")

    async with harness.build(Broken, lambda _: json_response({})) as p:
        with pytest.raises(KeyError):
            await p.collect(FetchWindow())
    record = (await harness.health.get_many(["fixture-open"]))["fixture-open"]
    assert record.last_error_code == "provider_bug"
    assert record.last_error_message == "unexpected KeyError in provider code"


async def test_a_health_store_outage_does_not_fail_the_fetch(harness: Harness) -> None:
    class DownStore:
        async def record_success(self, *args: object) -> None:
            raise HealthStoreUnavailableError("ConnectionError")

    harness.health = DownStore()  # type: ignore[assignment]
    async with harness.build(MockOpenProvider, lambda _: json_response({"items": []})) as p:
        result = await p.collect(FetchWindow())
    assert result.records == []


async def test_http_client_is_closed_with_the_provider(harness: Harness) -> None:
    async with harness.build(MockOpenProvider, lambda _: json_response({"items": []})) as p:
        pass
    with pytest.raises(RuntimeError):
        await p.http.get_json(FEED_URL)
