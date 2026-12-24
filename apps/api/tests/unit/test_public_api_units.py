"""Pure parts of the public API (ADR-0034): feed value parsing, stream positions,
API key format and route templates for usage counters."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest

from worldnexus.api.middleware import _route_template
from worldnexus.api.usage import UNMATCHED
from worldnexus.modules.events.earthquakes import earthquake_details, measured_earthquake
from worldnexus.modules.events.feeds import weather_details
from worldnexus.modules.events.stream import InvalidStreamPositionError, StreamPosition
from worldnexus.modules.identity.service import _KEY_PATTERN, _hash


def test_earthquake_values_are_type_checked() -> None:
    details = earthquake_details(
        {
            "magnitude": 5,
            "depth_km": float("nan"),
            "tsunami_flag": 1,
            "felt_reports": True,
            "magnitude_type": "  mww  ",
            "pager_alert": "x" * 100,
        }
    )
    assert details.magnitude == 5.0
    assert details.depth_km is None  # not finite
    assert details.tsunami_flag is None  # 1 is not a boolean
    assert details.felt_reports is None  # a boolean is not a count
    assert details.magnitude_type == "mww"
    assert details.pager_alert is not None and len(details.pager_alert) == 32


def test_an_earthquake_nobody_measured_has_no_details() -> None:
    assert measured_earthquake({"magnitude": "big", "article_headline": "Quake hits"}) is None
    measured = measured_earthquake({"depth_km": 10})
    assert measured is not None and measured.magnitude is None


def test_weather_keeps_named_numeric_values_only() -> None:
    details = weather_details(
        {
            "forecast": "yes",
            "wmo_weather_code": 99.0,
            "wind_speed_10m_max": {"value": 80, "unit": "km/h"},
            "Wind": {"value": 1},
            "rain_sum": {"value": None},
            "not_a_mapping": 3,
        }
    )
    assert details.forecast is False  # only a real true counts
    assert details.wmo_weather_code is None
    assert list(details.variables) == ["wind_speed_10m_max"]


def test_stream_position_round_trips_and_rejects_garbage() -> None:
    position = StreamPosition(datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC), uuid.uuid4())
    assert StreamPosition.decode(position.encode()) == position
    for bad in ["", "garbage", "MjAyNi0wMS0wMnxub3QtYS11dWlk"]:
        with pytest.raises(InvalidStreamPositionError):
            StreamPosition.decode(bad)


def test_api_key_pattern_and_hash() -> None:
    assert _KEY_PATTERN.fullmatch("wnx_abcdef1234_" + "A" * 43)
    assert not _KEY_PATTERN.fullmatch("wnx_ABCDEF1234_" + "A" * 43)
    assert not _KEY_PATTERN.fullmatch("abcdef1234_" + "A" * 43)
    assert len(_hash("wnx_x")) == 64


class _Route:
    path = "/{event_id}"


@pytest.mark.parametrize(
    ("scope", "status", "expected"),
    [
        (
            {
                "path": "/api/v1/events/0190-ab",
                "route": _Route(),
                "path_params": {"event_id": "0190-ab"},
            },
            200,
            "/api/v1/events/{event_id}",
        ),
        (
            {
                "path": "/api/v1/countries/IN/profile",
                "route": _Route(),
                "path_params": {"code": "IN"},
            },
            200,
            "/api/v1/countries/{code}/profile",
        ),
        ({"path": "/api/v1/nope"}, 404, UNMATCHED),
        ({"path": "/api/v1/openapi.json"}, 200, None),
        ({"path": "/favicon.ico"}, 404, None),
    ],
)
def test_route_templates_for_usage(
    scope: dict[str, Any], status: int, expected: str | None
) -> None:
    assert _route_template(scope, status) == expected
