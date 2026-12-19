import io
import json
import os
import stat
from pathlib import Path

import httpx2
import pytest

from tests import fixtures
from worldnexus_sdk import WorldNexus, cli, config


def run(
    argv: list[str], *responses: httpx2.Response, stdin: str = ""
) -> tuple[int, str, str, list[httpx2.Request]]:
    queue = list(responses)
    requests: list[httpx2.Request] = []
    seen: dict[str, object] = {}

    def handle(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        if not queue:
            raise httpx2.ConnectError("refused", request=request)
        return queue.pop(0)

    def factory(api_url: str | None, api_key: str, *, timeout: float) -> WorldNexus:
        seen.update(api_url=api_url, timeout=timeout)
        return WorldNexus(
            api_url,
            api_key,
            timeout=timeout,
            transport=httpx2.MockTransport(handle),
            sleep=lambda _: None,
        )

    out, err = io.StringIO(), io.StringIO()
    code = cli.main(argv, out=out, err=err, client_factory=factory)
    return code, out.getvalue(), err.getvalue(), requests


def test_events_search_prints_a_clean_table_with_credits() -> None:
    hostile = fixtures.event(1, title="Quake \x1b]8;;https://evil.example\x07click\u202e here")
    code, out, err, requests = run(
        ["events", "search", "big", "quake", "--country", "jp", "--since", "24h", "--limit", "5"],
        fixtures.ok(fixtures.page([hostile], next_cursor="c2")),
    )
    assert code == 0
    assert "\x1b" not in out and "\u202e" not in out and "\x07" not in out
    assert "SYNTHETIC attribution" in out
    assert "--cursor c2" in err
    params = requests[0].url.params
    assert params["q"] == "big quake"
    assert params["country"] == "JP"
    assert params["limit"] == "5"
    assert params["start"].endswith("+00:00")


def test_json_output_is_the_model_data() -> None:
    code, out, _, _ = run(
        ["--json", "events", "get", fixtures.EVENT_ID], fixtures.ok(fixtures.detail())
    )
    assert code == 0
    assert json.loads(out)["id"] == fixtures.EVENT_ID


def test_status_countries_earthquakes_and_sources() -> None:
    code, out, _, _ = run(
        ["status"],
        fixtures.ok({"status": "ok", "version": "0.1.0", "environment": "test"}),
        fixtures.ok({"status": "ready", "checks": {"database": {"status": "ok"}}}),
        fixtures.ok([fixtures.provider()]),
    )
    assert code == 0 and "Ready:       ready" in out and "synthetic-source" in out
    code, out, _, _ = run(
        ["countries", "list"], fixtures.ok([{"code": "JP", "alpha3": "JPN", "name": "Japan"}])
    )
    assert code == 0 and "JPN" in out
    code, out, _, requests = run(
        ["earthquakes", "--min-magnitude", "5.5"], fixtures.ok(fixtures.page([fixtures.quake()]))
    )
    assert code == 0 and "5.1" in out and requests[0].url.params["min_magnitude"] == "5.5"
    code, out, _, _ = run(["sources"], fixtures.ok([fixtures.provider()]))
    assert code == 0 and "CC0" in out


def test_exit_codes_for_api_connection_and_usage_errors() -> None:
    code, _, err, _ = run(
        ["events", "search", "--limit", "5"],
        fixtures.problem(
            422, "validation_error", errors=[{"location": ["query", "q"], "message": "short"}]
        ),
    )
    assert code == cli.EXIT_API_ERROR and "query.q: short" in err
    code, _, err, _ = run(["--api-url", "ftp://nope", "sources"])
    assert code == cli.EXIT_USAGE and "http" in err
    code, _, err, _ = run(["events", "get", "not-a-uuid"])
    assert code == cli.EXIT_USAGE and "UUID" in err
    code, _, err, _ = run(["--timeout", "1", "sources"])
    assert code == cli.EXIT_CONNECTION
    with pytest.raises(SystemExit) as usage:
        run(["events", "search", "--since", "yesterday-ish"])
    assert usage.value.code == 2


def test_config_set_show_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    path = config.config_path()
    code, out, _, _ = run(["config", "set", "api-url", "https://wn.example/api/v1"])
    assert code == 0 and str(path) in out
    monkeypatch.setattr("sys.stdin", io.StringIO("wnx_pre123_topsecretvalue\n"))
    code, _, _, _ = run(["config", "set", "api-key", "-"])
    assert code == 0
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert json.loads(Path(path).read_text()) == {
        "api-key": "wnx_pre123_topsecretvalue",
        "api-url": "https://wn.example",
    }
    code, out, _, _ = run(["config", "show"])
    assert "topsecret" not in out
    assert "wnx_pre123_…" in out and "https://wn.example  (config file)" in out
    monkeypatch.setenv("WORLDNEXUS_API_URL", "http://env.example")
    _, out, _, _ = run(["config", "show"])
    assert "http://env.example  (environment)" in out
    run(["config", "unset", "api-key"])
    assert "api-key" not in json.loads(Path(path).read_text())
    code, _, err, _ = run(["config", "set", "timeout", "-5"])
    assert code == cli.EXIT_USAGE and "timeout" in err


def test_saved_settings_reach_the_client() -> None:
    run(["config", "set", "api-url", "http://saved.example"])
    run(["config", "set", "timeout", "4"])
    _, _, _, requests = run(["sources"], fixtures.ok([]))
    assert str(requests[0].url).startswith("http://saved.example/api/v1/providers")


def test_parse_time_accepts_iso_and_durations() -> None:
    assert cli.parse_time("2026-12-01T00:00:00Z").tzinfo is not None
    assert cli.parse_time("7d") < cli.parse_time("1h")
    with pytest.raises(Exception, match="offset"):
        cli.parse_time("2026-12-01T00:00:00")


def test_events_credit_item_sources_when_the_page_lists_none() -> None:
    document = fixtures.page([fixtures.event(1), fixtures.event(2)])
    del document["sources"]
    code, out, _, _ = run(["events", "search"], fixtures.ok(document))
    assert code == 0
    assert out.count("SYNTHETIC attribution") == 1
