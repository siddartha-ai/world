"""Structured JSON log output."""

import json
import logging

from worldnexus.core.logging import JsonFormatter
from worldnexus.core.request_context import reset_request_id, set_request_id


def _record(message: str, **extra: object) -> logging.LogRecord:
    record = logging.LogRecord("worldnexus.test", logging.INFO, __file__, 1, message, None, None)
    for key, value in extra.items():
        setattr(record, key, value)
    return record


def test_formats_a_single_json_line_with_utc_timestamp() -> None:
    line = JsonFormatter().format(_record("hello", fields={"count": 3}))

    assert "\n" not in line
    payload = json.loads(line)
    assert payload["message"] == "hello"
    assert payload["level"] == "INFO"
    assert payload["logger"] == "worldnexus.test"
    assert payload["count"] == 3
    assert payload["timestamp"].endswith("Z")
    assert "request_id" not in payload


def test_includes_current_request_id() -> None:
    token = set_request_id("req-42")
    try:
        payload = json.loads(JsonFormatter().format(_record("inside a request")))
    finally:
        reset_request_id(token)

    assert payload["request_id"] == "req-42"


def test_fields_cannot_overwrite_core_keys() -> None:
    payload = json.loads(JsonFormatter().format(_record("real", fields={"message": "forged"})))
    assert payload["message"] == "real"


def test_bounds_message_length() -> None:
    payload = json.loads(JsonFormatter().format(_record("x" * 50_000)))
    assert len(payload["message"]) == 8_192
