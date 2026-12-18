# Canonical event specification

| | |
|---|---|
| Status | **Implemented**, schema version `1.0` ([ADR-0018](../decisions/0018-canonical-event-format.md)) |
| Pydantic schema | `apps/api/src/worldnexus/modules/events/schemas.py` (`CanonicalEvent`) |
| Taxonomy | `apps/api/src/worldnexus/modules/events/taxonomy.py` |
| Storage | `events_event` and its child tables ([database.md](database.md)), migration `0003` |
| Read/write | `record_canonical_event` and `load_canonical_event` in `worldnexus.modules.events` |

Every provider publishes events in its own shape. WorldNexus turns each one
into a single internal format, the **canonical event**, so the API, the globe
and analysis code deal with one structure whatever the source.

## 1. Two layers: raw and canonical

```
provider payload ──► sources_source_record   (raw, verbatim, never edited)
                          │  referenced by (source_slug, external_id)
                          ▼
              connector normalizes to CanonicalEvent ──► validation
                          │ valid                         │ invalid
                          ▼                               ▼
               events_event + child rows        record quarantined with
               (normalized only)                ValidationIssue list
```

- The **raw layer** is `sources_source_record.payload`: the provider's JSON,
  stored exactly as fetched, with its `content_hash`, `fetched_at` and URL.
  Normalization never writes to it. Re-normalizing after a bug fix reads it again.
- The **canonical layer** is `events_event` and its child tables. It holds only
  normalized values and points back at the raw records through
  `events_event_source`. Raw fields are never copied into `attributes`.
- A canonical event must cite at least one raw record, exactly one of them
  with role `origin` (ADR-0010).

## 2. Fields

All timestamps are timezone-aware and converted to UTC. Naive timestamps are
rejected. Coordinates are WGS 84 and always named `lat` / `lon`.

| Field | Type | Required | Rules | Stored in |
|---|---|---|---|---|
| `schema_version` | `"1.0"` | default | Fixed per format version | not stored |
| `id` | UUIDv7 | no | Set by the database; `None` before storage | `events_event.id` |
| `title` | text ≤ 500 | **yes** | Control characters removed, whitespace collapsed to one line, not blank | `title` |
| `description` | text ≤ 20,000 | no | Control characters removed; blank becomes null | `description` |
| `category` | `CategoryCode` | **yes** | One of the ten top-level categories (§3) | `category_id` |
| `subcategory` | slug | no | Must belong to `category` | `subcategory_id` |
| `severity` | `Severity` | default `unknown` | See §4 | `severity_*` |
| `status` | `active` \| `resolved` \| `retracted` | default `active` | See §5 | `status` |
| `occurred_at` | UTC datetime | **yes** | When it happened or starts; may be in the future (forecasts, scheduled events) | `occurred_at` |
| `occurred_until` | UTC datetime | no | ≥ `occurred_at` | `occurred_until` |
| `first_seen_at` | UTC datetime | **yes** | When WorldNexus first ingested a record of the event; not in the future | `first_seen_at` |
| `last_updated_at` | UTC datetime | **yes** | When the event's information last changed at the source; ≥ `first_seen_at`; not in the future | `last_updated_at` |
| `location` | `Location` | no | The primary point (§6) | `events_event_location` (`is_primary`) |
| `country_code` | ISO 3166-1 alpha-2 | no | Upper-case two letters; must exist in `geo_country` to store | `country_id` |
| `entities` | list of `EntityRef`, ≤ 200 | no | No entity twice in the same role (§7) | `events_entity`, `events_event_entity` |
| `source_records` | list of `SourceRecordRef`, 1–500 | **yes** | Exactly one `origin`; no record twice (§8) | `events_event_source` |
| `evidence` | list of `EvidenceRef`, ≤ 100 | no | Safe http(s) URIs, no duplicates (§9) | `events_event_evidence` |
| `confidence` | `Confidence` | no | See §10 | `confidence_*` |
| `attributes` | JSON object, ≤ 100 keys | no | Category-specific values | `attributes` (JSONB) |
| `missing_optional_fields` | list (computed) | output only | Names of optional parts the source did not provide | not stored |

`first_seen_at` / `last_updated_at` describe the event's information. They are
not the row's `created_at` / `updated_at`, which record database writes.
The ingestion pipeline sets `first_seen_at` to the first fetch of the origin
record and never moves it; because `last_updated_at` may not precede it, a
source's own earlier "updated" time is kept in the raw record and in
`attributes.source_updated_at` instead ([ADR-0020](../decisions/0020-ingestion-pipeline.md)).
The stored event also has `last_seen_at`, when any record of it was last
received, which is not part of the canonical format
([ADR-0021](../decisions/0021-enrichment-and-deduplication.md)).

Two attribute keys are read by enrichment ([enrichment.md](enrichment.md)):
`occurred_at_precision: "day"` (the time is a calendar day) and
`cross_reference_ids` (a list of `"<namespace>:<id>"` provider identifiers that
name the same event under other records, e.g. USGS network ids).

## 3. Categories and subcategories

Ten top-level categories, each with a fixed list of subcategories. Slugs are
unique across the whole tree. The taxonomy is WorldNexus's own vocabulary
(not world data), so migration `0003` seeds it into `events_category`.

| Category (`category`) | Subcategories (`subcategory`) |
|---|---|
| `geopolitics` | `armed-conflict`, `terrorism`, `civil-unrest`, `election`, `diplomacy`, `sanctions` |
| `natural-disaster` | `earthquake`, `volcanic-eruption`, `tsunami`, `wildfire`, `flood`, `landslide`, `drought` |
| `weather` | `tropical-cyclone`, `severe-thunderstorm`, `tornado`, `winter-storm`, `extreme-heat`, `extreme-cold`, `heavy-precipitation` |
| `finance` | `market-movement`, `monetary-policy`, `economic-indicator`, `corporate-action`, `sovereign-debt` |
| `cybersecurity` | `vulnerability`, `data-breach`, `ransomware`, `malware`, `ddos` |
| `technology` | `service-outage`, `product-launch`, `tech-regulation`, `space-launch` |
| `energy` | `power-outage`, `fuel-supply-disruption`, `energy-facility-incident`, `nuclear-incident` |
| `maritime` | `vessel-incident`, `piracy`, `port-disruption`, `shipping-route-disruption`, `oil-spill` |
| `aviation` | `aircraft-accident`, `aircraft-incident`, `airspace-restriction`, `airport-disruption` |
| `infrastructure` | `transport-disruption`, `telecom-outage`, `water-supply-disruption`, `structural-failure`, `industrial-accident` |

The subcategory is optional: leave it empty when no entry fits rather than
choosing a near miss. A flood is `natural-disaster/flood`; the rain warning
that preceded it is `weather/heavy-precipitation`.

In the database, `events_event.category_id` points at a top-level row and the
composite foreign key `(subcategory_id, category_id) → events_category(id, parent_id)`
guarantees the subcategory is a child of that category.

Changing the taxonomy needs a migration, an update to `taxonomy.py` (a test
compares the two) and an update to this table.

## 4. Severity

| Field | Type | Meaning |
|---|---|---|
| `level` | `unknown` \| `minor` \| `moderate` \| `severe` \| `extreme` | Canonical level, after the OASIS CAP 1.2 severity scale |
| `score` | decimal 0–1, 4 places | Normalization of the native value, when a mapping exists |
| `native_value` | decimal | The source's own figure (magnitude, CVSS score, ...) |
| `native_unit` | text ≤ 32 | Its unit or scale (`Mw`, `CVSS`, ...); needs `native_value` |

When `score` is known, `level` must be its band:

| Score | Level |
|---|---|
| 0 ≤ s < 0.25 | `minor` |
| 0.25 ≤ s < 0.5 | `moderate` |
| 0.5 ≤ s < 0.75 | `severe` |
| 0.75 ≤ s ≤ 1 | `extreme` |

A level without a score is allowed (for example a CAP alert that states its
severity). `unknown` means the source gives no severity, and then there can
be no score. The database enforces the same bands
(`ck_events_event_severity_level_matches_score`).

## 5. Status

| Status | Meaning |
|---|---|
| `active` | Happening now, or still relevant |
| `resolved` | Over: the source reports it ended, was lifted or was fixed. Cannot have an `occurred_until` in the future |
| `retracted` | The source withdrew it. Kept for audit; hidden from default listings |

Default listings show `active` and `resolved` events and hide `retracted` ones.

## 6. Location and country

`location` is the event's primary point, drawn on the globe:

| Field | Type | Rules |
|---|---|---|
| `lat` | float | −90 to 90, finite |
| `lon` | float | −180 to 180, finite |
| `precision` | `exact` \| `city` \| `region` \| `country` | How precise the point is |
| `place_name` | text ≤ 300 | Optional, as the source names it |
| `elevation_m` | decimal | Optional; negative is below sea level (earthquake depth) |

`country_code` is separate so a country-level event needs no point. A point
with `precision = country` requires `country_code`. An event with no location
(for example most vulnerabilities) has `location = null`; WorldNexus never
guesses a point. A country code must exist in `geo_country` to be stored.

## 7. Entities

Each `EntityRef` has `name` (≤ 300), `entity_type` (`person`, `organization`,
`group`, `facility`, `product`, `other`), `role` (`actor`, `target`,
`affected`, `mentioned`) and optionally `wikidata_id` (`Q…`),
`country_code`, `confidence` (0–1) and `mentioned_in` (the record that names
it, which must be one of the event's `source_records`).

An entity's identity is its Wikidata id when given, otherwise its type plus
its case-insensitive name. The same identity may appear in several roles but
not twice in one role. On storage an existing entity with the same identity
is reused.

## 8. Source records

Each `SourceRecordRef` names a stored raw record by its natural key,
`source_slug` + `external_id`, with a role:

| Role | Meaning |
|---|---|
| `origin` | The record the event was created from. Exactly one |
| `update` | A later revision of the same item |
| `corroborating` | Another record, usually from another source, reporting the same event |

To be stored, every referenced record must exist and have status `valid`.
Quarantined records cannot back an event.

## 9. Evidence

`EvidenceRef` cites material that supports the event without copying it:
`kind` (`web_page`, `bulletin`, `document`, `image`, `dataset`), `uri`
(≤ 2,048, absolute `http`/`https`, a host, no user name or password, no
whitespace), and optionally `title`, `publisher`, `retrieved_at`,
`content_hash` (SHA-256 hex of the content when retrieved) and `from_record`
(the raw record the reference came from, which must be one of the event's
`source_records`). A URI appears once per event.

Evidence differs from source records: a source record is ingested data;
evidence is a pointer to something a person can open to check the event.

## 10. Confidence

| Field | Type | Rules |
|---|---|---|
| `score` | decimal 0–1 | **required** |
| `level` | `low` \| `medium` \| `high` | **required**; must match the score's band |
| `method` | `source` \| `rule` \| `manual` \| `ai` | **required**; how it was assessed |
| `assessed_at` | UTC datetime | **required** |
| `rationale` | text ≤ 2,000 | optional |
| `model_name` | text ≤ 200 | **required when `method = ai`** (ADR-0010) |

Bands: low < 0.4 ≤ medium < 0.75 ≤ high. The whole block is optional, but if
present it is complete; the database enforces this
(`ck_events_event_confidence_complete`).

## 11. Validation

Validation is strict and never repairs data. Problems fall into two groups:

- **Incomplete:** a required field is missing (`missing`), text is blank
  (`blank_text`), there are no source records (`no_source_records`), a
  country-precision point has no country (`country_precision_without_country`).
- **Inconsistent:** fields contradict each other or the rules above.

| Code | Rule |
|---|---|
| `timezone_aware` | A timestamp has no time zone |
| `timestamp_in_future` | `first_seen_at` or `last_updated_at` is more than 5 minutes ahead of now |
| `period_reversed` | `occurred_until` < `occurred_at` |
| `last_updated_before_first_seen` | `last_updated_at` < `first_seen_at` |
| `resolved_before_end` | Status `resolved` but `occurred_until` is in the future |
| `subcategory_not_in_category` | Subcategory unknown or belongs to another category |
| `severity_level_mismatch` | Level is not the band of the score (includes `unknown` with a score) |
| `severity_unit_without_value` | `native_unit` without `native_value` |
| `confidence_level_mismatch` | Level is not the band of the score |
| `ai_confidence_without_model` | `method = ai` without `model_name` |
| `origin_count` | Not exactly one `origin` record |
| `duplicate_source_record` / `duplicate_entity` / `duplicate_evidence` | The same item listed twice |
| `unknown_source_record_reference` | `mentioned_in` / `from_record` cites a record not in `source_records` |
| `unsafe_uri` | Evidence URI is not plain http(s), or carries credentials |
| Pydantic codes | Types, ranges, patterns, lengths (`string_too_long`, `less_than_equal`, `extra_forbidden`, ...) |

Unknown fields are rejected (`extra_forbidden`) so a connector bug cannot
silently drop data. Lists and text are length-bounded because feed content is
untrusted.

`parse_canonical_event(data, now=...)` returns either a `CanonicalEvent` or a
list of `ValidationIssue(field, code, message)`, the shape stored in
`sources_source_record.validation_errors` when a record is quarantined.
Messages never echo the input value. Rules on the whole event run only once
every field is individually valid, so a broken record may report its field
errors first and its cross-field errors after those are fixed.

**Storage-time checks.** `record_canonical_event` also resolves references.
If the category is not seeded, a country is not in `geo_country`, or a source
record is unknown or quarantined, it raises `UnresolvedReferencesError`
listing every missing reference and writes nothing. The database repeats the
key rules as CHECK and foreign-key constraints, so raw SQL cannot bypass them.

## 12. Example

Synthetic test data (from `apps/api/tests/fixtures/synthetic_events.py`); not a real event.

```json
{
  "title": "FIXTURE: M5.8 earthquake, 14 km NE of Fixtureville",
  "category": "natural-disaster",
  "subcategory": "earthquake",
  "severity": {"level": "severe", "score": "0.58", "native_value": "5.8", "native_unit": "Mw"},
  "status": "active",
  "occurred_at": "2026-01-14T03:12:45Z",
  "first_seen_at": "2026-01-14T03:20:02Z",
  "last_updated_at": "2026-01-14T05:41:10Z",
  "location": {"lat": 38.2915, "lon": 21.7883, "precision": "exact", "elevation_m": "-10000.00"},
  "country_code": "XA",
  "source_records": [
    {"source_slug": "fixture-feed", "external_id": "fixture-eq-0001", "role": "origin"},
    {"source_slug": "fixture-agency", "external_id": "fixture-bulletin-77", "role": "corroborating"}
  ],
  "evidence": [
    {"kind": "web_page", "uri": "https://example.org/fixture/events/eq-0001",
     "from_record": {"source_slug": "fixture-feed", "external_id": "fixture-eq-0001"}}
  ],
  "confidence": {"score": "0.9", "level": "high", "method": "rule",
                 "assessed_at": "2026-01-14T05:41:10Z"}
}
```

## 13. Versioning

`schema_version` is `"1.0"`. Adding an optional field is a minor version;
removing or renaming a field, or tightening a rule so that stored events
would fail, is a major version and needs an ADR and a data migration.
