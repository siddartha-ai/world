"""SYNTHETIC TEST DATA. Not real events, places, organizations or observations.

These records exercise the canonical event format (one per category) with
realistic structure, but every value is invented for tests (ADR-0010):

- titles start with ``FIXTURE:`` and every place and organization is fictional;
- source slugs and external ids start with ``fixture``;
- countries use the ISO 3166 user-assigned range (``XA``-``XZ``), which no country holds;
- URIs are on ``example.org`` / ``example.com`` (reserved by RFC 2606);
- the only Wikidata id used, Q4115189, is Wikidata's own sandbox item, meant for tests.

They are not recorded provider responses and must never be loaded outside tests.
Connector contract tests use recorded real responses instead (tests/fixtures/<source>/).
"""

import copy
from datetime import UTC, datetime
from typing import Any

# Reference "now" for validation, so the future-timestamp rule is deterministic.
FIXTURE_NOW = datetime(2026, 1, 20, 12, 0, tzinfo=UTC)
FIXTURE_SOURCE = "fixture-feed"
FIXTURE_SOURCE_B = "fixture-agency"
SANDBOX_WIKIDATA_ID = "Q4115189"

# Any: JSON-shaped test input, deliberately untyped like real provider output.
SyntheticEvent = dict[str, Any]


def _record(external_id: str, role: str = "origin", source: str = FIXTURE_SOURCE) -> SyntheticEvent:
    return {"source_slug": source, "external_id": external_id, "role": role}


_EXAMPLES: dict[str, SyntheticEvent] = {
    "natural-disaster": {
        "title": "FIXTURE: M5.8 earthquake, 14 km NE of Fixtureville",
        "description": "Synthetic test event. Shallow earthquake felt across the fixture region.",
        "category": "natural-disaster",
        "subcategory": "earthquake",
        "severity": {
            "level": "severe",
            "score": "0.58",
            "native_value": "5.8",
            "native_unit": "Mw",
        },
        "status": "active",
        "occurred_at": "2026-01-14T03:12:45Z",
        "first_seen_at": "2026-01-14T03:20:02Z",
        "last_updated_at": "2026-01-14T05:41:10Z",
        "location": {
            "lat": 38.2915,
            "lon": 21.7883,
            "precision": "exact",
            "place_name": "14 km NE of Fixtureville",
            "elevation_m": "-10000.00",
        },
        "country_code": "XA",
        "source_records": [
            _record("fixture-eq-0001"),
            _record("fixture-eq-0001-rev2", "update"),
            _record("fixture-bulletin-77", "corroborating", FIXTURE_SOURCE_B),
        ],
        "evidence": [
            {
                "kind": "web_page",
                "uri": "https://example.org/fixture/events/eq-0001",
                "title": "FIXTURE: event page",
                "publisher": "Fixture Seismic Network",
                "retrieved_at": "2026-01-14T03:20:02Z",
                "from_record": {"source_slug": FIXTURE_SOURCE, "external_id": "fixture-eq-0001"},
            }
        ],
        "confidence": {
            "score": "0.9",
            "level": "high",
            "method": "rule",
            "assessed_at": "2026-01-14T05:41:10Z",
            "rationale": "Reviewed solution plus one corroborating agency bulletin.",
        },
        "attributes": {"magnitude_type": "mww", "depth_km": 10.0, "fixture": True},
    },
    "weather": {
        "title": "FIXTURE: Tropical Storm Fixturia warning for the Fixture Coast",
        "category": "weather",
        "subcategory": "tropical-cyclone",
        "severity": {"level": "extreme"},
        "status": "active",
        "occurred_at": "2026-01-19T00:00:00Z",
        "occurred_until": "2026-01-22T00:00:00Z",
        "first_seen_at": "2026-01-18T21:00:00Z",
        "last_updated_at": "2026-01-19T09:00:00Z",
        "location": {"lat": -17.5, "lon": 178.9, "precision": "region"},
        "country_code": "XB",
        "source_records": [_record("fixture-wx-warning-12")],
    },
    "geopolitics": {
        "title": "FIXTURE: Parliamentary election held in the Republic of Fixturia",
        "category": "geopolitics",
        "subcategory": "election",
        "status": "resolved",
        "occurred_at": "2026-01-11T07:00:00+02:00",
        "occurred_until": "2026-01-11T21:00:00+02:00",
        "first_seen_at": "2026-01-11T06:00:00Z",
        "last_updated_at": "2026-01-12T10:00:00Z",
        "country_code": "XC",
        "entities": [
            {
                "name": "Fixturia Electoral Commission",
                "entity_type": "organization",
                "role": "actor",
                "country_code": "XC",
            }
        ],
        "source_records": [_record("fixture-news-5521")],
    },
    "finance": {
        "title": "FIXTURE: Central Bank of Fixturia raises policy rate by 25 bp",
        "category": "finance",
        "subcategory": "monetary-policy",
        "severity": {"level": "moderate", "native_value": "0.25", "native_unit": "pp"},
        "occurred_at": "2026-01-15T12:00:00Z",
        "first_seen_at": "2026-01-15T12:01:30Z",
        "last_updated_at": "2026-01-15T12:01:30Z",
        "country_code": "XC",
        "entities": [
            {
                "name": "Central Bank of Fixturia",
                "entity_type": "organization",
                "role": "actor",
                "country_code": "XC",
                "confidence": "1",
            }
        ],
        "source_records": [_record("fixture-cb-press-2026-01")],
        "evidence": [
            {
                "kind": "document",
                "uri": "https://example.org/fixture/press/2026-01.pdf",
                "content_hash": "a" * 64,
            }
        ],
    },
    "cybersecurity": {
        "title": "FIXTURE: Remote code execution vulnerability in FixtureServer 4.2",
        "description": "Synthetic advisory. No location: cyber events are not placed on the "
        "globe unless the source gives one.",
        "category": "cybersecurity",
        "subcategory": "vulnerability",
        "severity": {
            "level": "extreme",
            "score": "0.98",
            "native_value": "9.8",
            "native_unit": "CVSS",
        },
        "occurred_at": "2026-01-16T15:00:00Z",
        "first_seen_at": "2026-01-16T15:30:00Z",
        "last_updated_at": "2026-01-17T08:00:00Z",
        "entities": [
            {"name": "FixtureServer", "entity_type": "product", "role": "affected"},
            {"name": "Fixture Software Ltd", "entity_type": "organization", "role": "mentioned"},
        ],
        "source_records": [_record("FIXTURE-ADV-2026-0001")],
        "evidence": [
            {
                "kind": "bulletin",
                "uri": "https://example.com/fixture/advisories/0001",
                "publisher": "Fixture CERT",
            }
        ],
        "confidence": {
            "score": "0.6",
            "level": "medium",
            "method": "ai",
            "model_name": "fixture-model",
            "assessed_at": "2026-01-17T08:00:00Z",
        },
    },
    "technology": {
        "title": "FIXTURE: Outage at FixtureCloud object storage, eu-fixture-1",
        "category": "technology",
        "subcategory": "service-outage",
        "severity": {"level": "minor", "score": "0.2"},
        "status": "resolved",
        "occurred_at": "2026-01-13T09:05:00Z",
        "occurred_until": "2026-01-13T10:40:00Z",
        "first_seen_at": "2026-01-13T09:12:00Z",
        "last_updated_at": "2026-01-13T10:45:00Z",
        "entities": [{"name": "FixtureCloud", "entity_type": "organization", "role": "affected"}],
        "source_records": [_record("fixture-status-incident-88")],
    },
    "energy": {
        "title": "FIXTURE: Grid outage affects 120,000 customers in Fixture Province",
        "category": "energy",
        "subcategory": "power-outage",
        "severity": {"level": "moderate", "score": "0.4"},
        "occurred_at": "2026-01-18T18:30:00Z",
        "first_seen_at": "2026-01-18T18:45:00Z",
        "last_updated_at": "2026-01-18T20:00:00Z",
        "location": {"lat": 45.1, "lon": -75.2, "precision": "region"},
        "country_code": "XD",
        "source_records": [_record("fixture-grid-0455")],
    },
    "maritime": {
        "title": "FIXTURE: Cargo vessel FIXTURE STAR aground near Port Fixture",
        "category": "maritime",
        "subcategory": "vessel-incident",
        "occurred_at": "2026-01-17T23:10:00Z",
        "first_seen_at": "2026-01-18T01:00:00Z",
        "last_updated_at": "2026-01-18T01:00:00Z",
        "location": {"lat": 1.2, "lon": 103.9, "precision": "city", "place_name": "Port Fixture"},
        "entities": [{"name": "FIXTURE STAR", "entity_type": "other", "role": "affected"}],
        "source_records": [_record("fixture-mar-3141")],
    },
    "aviation": {
        "title": "FIXTURE: Temporary airspace restriction over Fixture Valley",
        "category": "aviation",
        "subcategory": "airspace-restriction",
        "occurred_at": "2026-01-25T06:00:00Z",
        "occurred_until": "2026-01-25T18:00:00Z",
        "first_seen_at": "2026-01-19T10:00:00Z",
        "last_updated_at": "2026-01-19T10:00:00Z",
        "location": {"lat": 47.0, "lon": 8.0, "precision": "region"},
        "country_code": "XE",
        "source_records": [_record("fixture-notam-A0001")],
    },
    "infrastructure": {
        "title": "FIXTURE: Bridge closed after structural damage on Fixture Highway 9",
        "category": "infrastructure",
        "subcategory": "structural-failure",
        "severity": {"level": "severe"},
        "occurred_at": "2026-01-12T14:00:00Z",
        "first_seen_at": "2026-01-12T14:20:00Z",
        "last_updated_at": "2026-01-12T16:00:00Z",
        "location": {"lat": -33.9, "lon": 151.2, "precision": "exact"},
        "country_code": "XF",
        "entities": [
            {
                "name": "Fixture Sandbox Item",
                "entity_type": "facility",
                "role": "affected",
                "wikidata_id": SANDBOX_WIKIDATA_ID,
            }
        ],
        "source_records": [_record("fixture-traffic-778")],
    },
}


def example(category: str) -> SyntheticEvent:
    """A fresh, valid synthetic record for ``category`` (a deep copy; mutate freely)."""
    return copy.deepcopy(_EXAMPLES[category])


def all_examples() -> dict[str, SyntheticEvent]:
    return {category: example(category) for category in _EXAMPLES}


# A provider payload in an imaginary provider's own shape, before normalization.
# Stored verbatim as a source record to prove it is kept apart from the canonical event.
RAW_PROVIDER_PAYLOAD: dict[str, Any] = {  # Any: provider-shaped JSON
    "fixture": True,
    "type": "Feature",
    "id": "fixture-eq-0001",
    "properties": {"mag": 5.8, "place": "14 km NE of Fixtureville", "time": 1768360365000},
    "geometry": {"type": "Point", "coordinates": [21.7883, 38.2915, 10.0]},
}
