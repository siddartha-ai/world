"""End-to-end over the real stdio transport: the client launches ``python -m
worldnexus_mcp`` as a subprocess, which calls a local fixture HTTP server
standing in for the WorldNexus API."""

import json
import subprocess
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from mcp import Client, StdioServerParameters

from tests.fixtures import envelope, event, page

pytestmark = pytest.mark.anyio


class _FixtureApi(BaseHTTPRequestHandler):
    seen: list[str] = []  # noqa: RUF012 - shared across handler instances on purpose

    def do_GET(self) -> None:
        type(self).seen.append(self.path)
        body = json.dumps(envelope(page([event("Fixture stdio event")]))).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return  # keep test output quiet


@pytest.fixture
def fixture_api() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _FixtureApi)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()


async def test_stdio_round_trip(fixture_api: str) -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "worldnexus_mcp"],
        env={"WORLDNEXUS_API_URL": fixture_api, "PATH": ""},
    )
    async with Client(params, read_timeout_seconds=30) as client:
        tools = (await client.list_tools()).tools
        assert len(tools) == 8
        result = await client.call_tool("search_global_events", {"query": "fixture"})
    assert not result.is_error
    assert result.structured_content is not None
    assert result.structured_content["data"]["items"][0]["title"] == "Fixture stdio event"
    assert _FixtureApi.seen and _FixtureApi.seen[-1].startswith("/api/v1/events?")


def test_bad_configuration_exits_with_an_error() -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "worldnexus_mcp"],
        env={"WORLDNEXUS_API_URL": "ftp://nope"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert completed.returncode == 2
    assert "invalid configuration" in completed.stderr
