"""SYNTHETIC API responses for SDK tests (ADR-0010).

Shaped like the public API's documents; every value is made up and labelled.
They are not real events and never leave the test suite.
"""

from typing import Any

import httpx2

EVENT_ID = "0193f3a0-0000-7000-8000-000000000001"
SOURCE: dict[str, Any] = {
    "slug": "synthetic-source",
    "name": "SYNTHETIC test source",
    "license": "SYNTHETIC license",
    "attribution": "SYNTHETIC attribution",
    "homepage_url": None,
    "terms_url": None,
    "source_type": "primary",
}


def event(index: int = 1, **overrides: Any) -> dict[str, Any]:
    document: dict[str, Any] = {
        "id": f"0193f3a0-0000-7000-8000-{index:012d}",
        "title": f"SYNTHETIC event {index}",
        "description": "SYNTHETIC fixture, not a real event",
        "category": {"slug": "natural-hazard", "name": "Natural hazard"},
        "subcategory": {"slug": "earthquake", "name": "Earthquake"},
        "status": "active",
        "occurred_at": "2026-12-01T00:00:00Z",
        "occurred_until": None,
        "published_at": None,
        "last_updated_at": "2026-12-01T00:05:00Z",
        "severity": {"level": "moderate", "native": "5.1", "unit": "magnitude"},
        "country": {"code": "JP", "name": "Japan", "method": "source"},
        "location": {"lat": 35.0, "lon": 139.0, "precision": "exact", "place_name": None},
        "source": SOURCE,
        "source_url": "https://example.org/synthetic",
    }
    document.update(overrides)
    return document


def detail() -> dict[str, Any]:
    return event(
        first_seen_at="2026-12-01T00:01:00Z",
        last_seen_at="2026-12-01T00:05:00Z",
        confidence=None,
        locations=[],
        evidence=[{"url": "https://example.org/synthetic"}],
        source_records=[{"source": SOURCE}],
    )


def quake(index: int = 1) -> dict[str, Any]:
    return event(
        index,
        earthquake={
            "magnitude": 5.1,
            "magnitude_type": "mw",
            "depth_km": 10.0,
            "review_status": "reviewed",
            "tsunami_flag": False,
            "felt_reports": None,
            "significance": None,
            "pager_alert": None,
            "mmi": None,
        },
    )


def provider() -> dict[str, Any]:
    return {
        "slug": "synthetic-source",
        "name": "SYNTHETIC provider",
        "description": "SYNTHETIC",
        "domain": "natural-hazard",
        "publisher": "SYNTHETIC",
        "homepage_url": "https://example.org",
        "documentation_url": "https://example.org/docs",
        "terms_url": "https://example.org/terms",
        "review_doc": "docs/data-sources/synthetic.md",
        "attribution": {"text": "SYNTHETIC", "url": None, "license": "CC0", "license_url": None},
        "access": {},
        "auth": {},
        "enabled": True,
        "config_errors": [],
        "health": {
            "status": "healthy",
            "last_attempt_at": None,
            "last_success_at": "2026-12-01T00:00:00Z",
            "last_failure_at": None,
            "consecutive_failures": 0,
            "last_error_code": None,
            "last_error_message": None,
            "rate_limited_until": None,
        },
    }


def page(items: list[dict[str, Any]], next_cursor: str | None = None) -> dict[str, Any]:
    return {"items": items, "page": {"next_cursor": next_cursor, "limit": 50}, "sources": [SOURCE]}


def ok(data: Any, request_id: str = "req-1") -> httpx2.Response:
    return httpx2.Response(200, json={"data": data, "meta": {"request_id": request_id}})


def problem(status: int, code: str, **extra: Any) -> httpx2.Response:
    headers = extra.pop("headers", {})
    body = {"title": "Error", "status": status, "code": code, "request_id": "req-err", **extra}
    return httpx2.Response(
        status, json=body, headers={"Content-Type": "application/problem+json", **headers}
    )
