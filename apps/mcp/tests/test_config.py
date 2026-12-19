"""Configuration and content-safety helpers."""

import pytest
from pydantic import ValidationError

from worldnexus_mcp.client import WorldNexusClient
from worldnexus_mcp.config import McpConfig
from worldnexus_mcp.safety import attributions, clean_text, sanitize


def test_defaults_and_environment() -> None:
    assert McpConfig.from_env({}).api_url == "http://localhost:8000"
    config = McpConfig.from_env(
        {
            "WORLDNEXUS_API_URL": "https://worldnexus.example/",
            "WORLDNEXUS_API_KEY": "  wnx_fixture00_secret  ",
            "WORLDNEXUS_TIMEOUT_SECONDS": "5",
        }
    )
    assert config.api_url == "https://worldnexus.example"
    assert config.api_key is not None
    assert config.api_key.get_secret_value() == "wnx_fixture00_secret"
    assert "secret" not in repr(config)
    assert config.timeout_seconds == 5


@pytest.mark.parametrize(
    "url",
    [
        "ftp://worldnexus.example",
        "https://user:pw@worldnexus.example",
        "https://worldnexus.example/?key=x",
        "not a url",
    ],
)
def test_rejects_unsafe_urls(url: str) -> None:
    with pytest.raises(ValidationError):
        McpConfig.from_env({"WORLDNEXUS_API_URL": url})


def test_rejects_unexpected_paths() -> None:
    client = WorldNexusClient(McpConfig())
    for path in ["events", "/../admin", "/events?x=1", "http://evil.example/"]:
        with pytest.raises(ValueError, match="unexpected API path"):
            # The coroutine raises before any request is made.
            client.get(path).send(None)


def test_sanitize_bounds_depth_and_keys() -> None:
    deep: object = "x"
    for _ in range(15):
        deep = {"k": deep}
    cleaned = sanitize(deep)
    text = str(cleaned)
    assert "nested too deeply" in text
    assert clean_text("a\u200bb\tc\nd\x1b") == "ab\tc\nd"


def test_attributions_are_collected_once_per_source() -> None:
    source = {"slug": "s", "name": "S", "license": "L", "attribution": "A"}
    found = attributions({"items": [{"source": source}, {"source": source}], "sources": [source]})
    assert found == [source]


def test_attributions_also_read_profile_credits() -> None:
    credit = {"source_name": "Fixture feed", "attribution": "fixture credit", "source_url": None}
    found = attributions({"events": [{"sources": [credit]}, {"sources": [credit]}]})
    assert found == [
        {"slug": None, "name": "Fixture feed", "license": None, "attribution": "fixture credit"}
    ]
