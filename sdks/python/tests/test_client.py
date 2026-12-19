from collections.abc import Callable
from datetime import UTC, datetime

import httpx2
import pytest

from tests import fixtures
from worldnexus_sdk import (
    ApiConnectionError,
    AuthenticationError,
    ConfigurationError,
    NotFoundError,
    RateLimitError,
    ServerError,
    ValidationError,
    WorldNexus,
)

Handler = Callable[[httpx2.Request], httpx2.Response]


class Recorder:
    """A mock transport that answers from a list and records requests and sleeps."""

    def __init__(self, *responses: httpx2.Response | Handler) -> None:
        self.responses = list(responses)
        self.requests: list[httpx2.Request] = []
        self.sleeps: list[float] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        answer = self.responses.pop(0)
        return answer(request) if callable(answer) else answer

    def client(self, **kwargs: object) -> WorldNexus:
        return WorldNexus(
            kwargs.pop("api_url", "http://wn.test"),  # type: ignore[arg-type]
            transport=httpx2.MockTransport(self.handle),
            sleep=self.sleeps.append,
            **kwargs,  # type: ignore[arg-type]
        )


def test_search_sends_filters_and_parses_the_page() -> None:
    recorder = Recorder(fixtures.ok(fixtures.page([fixtures.event()], next_cursor="c2")))
    with recorder.client() as client:
        page = client.events.search(
            "quake",
            categories=["earthquake"],
            countries=["jp", "np"],
            severities=["severe", "extreme"],
            since=datetime(2026, 12, 1, tzinfo=UTC),
            bbox=(130.0, 30.0, 145.0, 45.0),
            limit=10,
        )
    request = recorder.requests[0]
    assert request.method == "GET"
    assert request.url.path == "/api/v1/events"
    params = request.url.params
    assert params.get_list("country") == ["JP", "NP"]
    assert params.get_list("severity") == ["severe", "extreme"]
    assert params["q"] == "quake"
    assert params["start"] == "2026-12-01T00:00:00+00:00"
    assert params["bbox"] == "130.0,30.0,145.0,45.0"
    assert params["limit"] == "10"
    assert "end" not in params and "cursor" not in params
    assert page.next_cursor == "c2"
    assert page.request_id == "req-1"
    assert page.items[0].title == "SYNTHETIC event 1"
    assert page.items[0].severity.level == "moderate"
    assert page.sources[0].attribution == "SYNTHETIC attribution"


def test_iter_follows_cursors_and_stops_at_max_items() -> None:
    recorder = Recorder(
        fixtures.ok(fixtures.page([fixtures.event(1), fixtures.event(2)], next_cursor="c2")),
        fixtures.ok(fixtures.page([fixtures.event(3), fixtures.event(4)], next_cursor="c3")),
    )
    with recorder.client() as client:
        titles = [e.title for e in client.events.iter("x", max_items=3, page_size=2)]
    assert titles == ["SYNTHETIC event 1", "SYNTHETIC event 2", "SYNTHETIC event 3"]
    assert recorder.requests[1].url.params["cursor"] == "c2"
    assert len(recorder.requests) == 2


def test_iter_stops_on_the_last_page() -> None:
    recorder = Recorder(fixtures.ok(fixtures.page([fixtures.quake(1)])))
    with recorder.client() as client:
        quakes = list(client.earthquakes.iter(min_magnitude=5))
    assert [q.earthquake.magnitude for q in quakes] == [5.1]
    assert recorder.requests[0].url.params["min_magnitude"] == "5"


def test_get_returns_the_detail_and_keeps_unknown_fields() -> None:
    document = fixtures.detail() | {"added_in_a_later_api": 1}
    recorder = Recorder(fixtures.ok(document))
    with recorder.client() as client:
        event = client.events.get(fixtures.EVENT_ID.upper())
    assert recorder.requests[0].url.path == f"/api/v1/events/{fixtures.EVENT_ID}"
    assert event.evidence[0]["url"] == "https://example.org/synthetic"
    assert event.model_extra == {"added_in_a_later_api": 1}


def test_bad_arguments_fail_before_any_request() -> None:
    recorder = Recorder()
    with recorder.client() as client:
        with pytest.raises(ValueError, match="UUID"):
            client.events.get("../admin")
        with pytest.raises(ValueError, match="timezone-aware"):
            client.events.search(since=datetime(2026, 1, 1))  # noqa: DTZ001 - the point of the test
        with pytest.raises(ValueError, match="limit"):
            client.events.search(limit=500)
        with pytest.raises(ValueError, match="country code"):
            client.countries.get("J/P")
    assert recorder.requests == []


def test_api_key_header_from_argument_or_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    recorder = Recorder(fixtures.ok([]), fixtures.ok([]), fixtures.ok([]))
    with recorder.client(api_key="wnx_abc_secret") as client:
        client.countries.list()
        assert client.has_api_key
    monkeypatch.setenv("WORLDNEXUS_API_KEY", "wnx_env_secret")
    with recorder.client() as client:
        client.countries.list()
    with recorder.client(api_key="") as client:  # explicit empty: no key, ignore env
        client.countries.list()
        assert not client.has_api_key
    keys = [r.headers.get("X-API-Key") for r in recorder.requests]
    assert keys == ["wnx_abc_secret", "wnx_env_secret", None]
    assert recorder.requests[0].headers["User-Agent"].startswith("worldnexus-sdk-python/")


def test_api_url_from_environment_and_normalized(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WORLDNEXUS_API_URL", "https://wn.example/api/v1/")
    assert WorldNexus().api_url == "https://wn.example"
    with pytest.raises(ConfigurationError, match="credentials"):
        WorldNexus("https://user:pw@wn.example")
    with pytest.raises(ConfigurationError, match="http"):
        WorldNexus("ftp://wn.example")
    with pytest.raises(ConfigurationError, match="query"):
        WorldNexus("https://wn.example?key=1")


def test_retries_503_then_succeeds_with_backoff() -> None:
    recorder = Recorder(fixtures.problem(503, "unavailable"), fixtures.ok([]))
    with recorder.client() as client:
        assert client.countries.list() == []
    assert len(recorder.requests) == 2
    assert len(recorder.sleeps) == 1 and 0.25 <= recorder.sleeps[0] <= 0.5


def test_retry_after_is_honoured_and_capped() -> None:
    recorder = Recorder(
        fixtures.problem(429, "rate_limited", headers={"Retry-After": "7"}),
        fixtures.problem(429, "rate_limited", headers={"Retry-After": "120"}),
        fixtures.ok([]),
    )
    with recorder.client() as client:
        client.countries.list()
    assert recorder.sleeps == [7.0, 30.0]


def test_rate_limit_error_after_retries_run_out() -> None:
    limited = fixtures.problem(
        429, "rate_limited", detail="slow down", headers={"Retry-After": "3"}
    )
    recorder = Recorder(limited, limited)
    with recorder.client(max_retries=1) as client, pytest.raises(RateLimitError) as caught:
        client.countries.list()
    assert caught.value.retry_after == 3.0
    assert caught.value.code == "rate_limited"
    assert caught.value.request_id == "req-err"
    assert "slow down" in str(caught.value)


def test_errors_map_to_specific_classes_and_are_not_retried() -> None:
    recorder = Recorder(
        fixtures.problem(404, "not_found"),
        fixtures.problem(401, "invalid_api_key"),
        fixtures.problem(
            422, "validation_error", errors=[{"location": ["query", "limit"], "message": "too big"}]
        ),
        fixtures.problem(500, "internal_error"),
    )
    with recorder.client() as client:
        with pytest.raises(NotFoundError) as not_found:
            client.events.get(fixtures.EVENT_ID)
        with pytest.raises(AuthenticationError):
            client.countries.list()
        with pytest.raises(ValidationError) as invalid:
            client.countries.list()
        with pytest.raises(ServerError):
            client.countries.list()
    assert not_found.value.status == 404 and not_found.value.code == "not_found"
    assert invalid.value.errors == [{"location": ["query", "limit"], "message": "too big"}]
    assert recorder.sleeps == []


def test_connection_failures_are_retried_then_raised() -> None:
    def refuse(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("refused", request=request)

    recorder = Recorder(refuse, refuse, refuse)
    with recorder.client() as client, pytest.raises(ApiConnectionError, match="Could not reach"):
        client.countries.list()
    assert len(recorder.requests) == 3


def test_non_api_answers_and_redirects_are_connection_errors() -> None:
    recorder = Recorder(
        httpx2.Response(200, text="<html>not the API</html>"),
        httpx2.Response(302, headers={"Location": "https://elsewhere.example/login"}),
    )
    with recorder.client() as client:
        with pytest.raises(ApiConnectionError, match="not JSON"):
            client.countries.list()
        with pytest.raises(ApiConnectionError, match="redirected"):
            client.countries.list()
    assert len(recorder.requests) == 2


def test_countries_sources_weather_and_status() -> None:
    weather = fixtures.event(
        5, weather={"forecast": True, "wmo_weather_code": 65, "variables": {"rain_mm": 80}}
    )
    recorder = Recorder(
        fixtures.ok([{"code": "JP", "alpha3": "JPN", "name": "Japan"}]),
        fixtures.ok({"code": "JP", "alpha3": "JPN", "name": "Japan"}),
        fixtures.ok(fixtures.page([weather])),
        fixtures.ok({"status": "ok", "version": "0.1.0", "environment": "test"}),
        fixtures.ok({"status": "ready", "checks": {"database": {"status": "ok"}}}),
        fixtures.ok([fixtures.provider()]),
    )
    with recorder.client() as client:
        assert client.countries.list()[0].alpha3 == "JPN"
        assert client.countries.get("jpn").name == "Japan"
        assert client.weather.list("Osaka").items[0].weather.forecast is True
        status = client.status()
    assert recorder.requests[1].url.path == "/api/v1/countries/JPN"
    assert recorder.requests[2].url.params["q"] == "Osaka"
    assert status.readiness.status == "ready"
    assert status.providers[0].health.status == "healthy"
    assert [r.url.path for r in recorder.requests[3:]] == [
        "/api/v1/health",
        "/api/v1/health/ready",
        "/api/v1/providers",
    ]


def test_version_matches_pyproject() -> None:
    import tomllib
    from pathlib import Path

    import worldnexus_sdk

    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())
    assert worldnexus_sdk.__version__ == project["project"]["version"]
