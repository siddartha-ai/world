"""SYNTHETIC fixtures shaped like WorldNexus API responses (ADR-0010).

Hand-written to match the documented response schemas; every title says
"fixture". They are not real events and never leave the tests.
"""

from typing import Any

FIXTURE_SOURCE: dict[str, Any] = {
    "slug": "fixture-seismic",
    "name": "Fixture seismic network",
    "license": "fixture: test data, not a real license",
    "attribution": "fixture: test data, not real",
    "homepage_url": None,
    "terms_url": None,
    "source_type": "primary",
}

EVENT_ID = "01900000-0000-7000-8000-000000000001"


def event(title: str = "Fixture M5.0 earthquake") -> dict[str, Any]:
    return {
        "id": EVENT_ID,
        "title": title,
        "description": None,
        "category": {"slug": "natural-disaster", "name": "Natural disaster"},
        "subcategory": {"slug": "earthquake", "name": "Earthquake"},
        "status": "active",
        "occurred_at": "2026-04-01T00:00:00Z",
        "occurred_until": None,
        "last_updated_at": "2026-04-01T00:10:00Z",
        "severity": {"level": "moderate", "native": "5.0", "unit": "mww"},
        "country": {"code": "JP", "name": "Japan", "method": "source"},
        "location": {"lat": 35.0, "lon": 139.0, "precision": "exact", "place_name": "Fixture"},
        "source": FIXTURE_SOURCE,
        "source_url": "https://example.invalid/fixture",
        "published_at": "2026-04-01T00:05:00Z",
    }


def envelope(data: Any, request_id: str = "fixture-request") -> dict[str, Any]:
    return {"data": data, "meta": {"request_id": request_id}}


def page(items: list[dict[str, Any]]) -> dict[str, Any]:
    return {"items": items, "page": {"next_cursor": None, "limit": 20}}


def problem(status: int, code: str, detail: str) -> dict[str, Any]:
    return {"title": "Error", "status": status, "code": code, "detail": detail}
