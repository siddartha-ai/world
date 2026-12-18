"""SYNTHETIC TEST DATA for enrichment and deduplication. Not real events (ADR-0010).

Builds canonical events ("reports") that differ in exactly the ways a test
needs: titles start with ``FIXTURE:``, places are fictional, source slugs and
external ids start with ``fixture``, countries use the user-assigned ISO range
(``XA``-``XZ``). Tests of country *parsing* pass real country names as plain
strings to the parser; they never describe a real event.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from worldnexus.modules.events.schemas import CanonicalEvent

FIXTURE_NOW = datetime(2026, 1, 20, 12, 0, tzinfo=UTC)
OCCURRED = datetime(2026, 1, 20, 9, 30, tzinfo=UTC)
# A fictional point; every test moves away from it with offset_km().
BASE_LAT, BASE_LON = 10.0, 20.0
KM_PER_DEGREE_LAT = 111.195


def offset_lat(km: float) -> float:
    """BASE_LAT moved ``km`` kilometres north."""
    return BASE_LAT + km / KM_PER_DEGREE_LAT


def report(
    external_id: str,
    *,
    title: str = "FIXTURE: Protest in Fixtureville",
    source: str = "fixture-feed",
    category: str = "geopolitics",
    subcategory: str | None = "civil-unrest",
    occurred_at: datetime = OCCURRED,
    location: dict[str, Any] | bool | None = True,  # True: the default point
    lat: float = BASE_LAT,
    lon: float = BASE_LON,
    precision: str = "city",
    place_name: str | None = "Fixtureville, Fixture Region",
    **extra: Any,  # Any: other CanonicalEvent fields, as JSON-shaped input
) -> CanonicalEvent:
    data: dict[str, Any] = {
        "title": title,
        "category": category,
        "subcategory": subcategory,
        "occurred_at": occurred_at,
        "first_seen_at": FIXTURE_NOW - timedelta(minutes=5),
        "last_updated_at": FIXTURE_NOW - timedelta(minutes=5),
        "source_records": [{"source_slug": source, "external_id": external_id, "role": "origin"}],
    }
    if location is True:
        data["location"] = {"lat": lat, "lon": lon, "precision": precision}
        if place_name is not None:
            data["location"]["place_name"] = place_name
    elif isinstance(location, dict):
        data["location"] = location
    data.update(extra)
    return CanonicalEvent.model_validate(data, context={"now": FIXTURE_NOW})
