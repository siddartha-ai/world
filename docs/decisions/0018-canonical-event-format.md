# ADR-0018: Canonical event format

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

Every provider publishes events in its own structure. The project owner asked
for one standardized internal event format with: event ID, title,
description, category, subcategory, severity, status, occurrence, first-seen
and last-updated timestamps, coordinates, location precision, country,
associated entities, source records, evidence references and confidence
metadata; ten named categories; Pydantic schemas and SQLAlchemy models;
validation rules for incomplete or inconsistent records; original provider
data kept separate from normalized records; unit tests with clearly labelled
synthetic fixtures; and a written specification.

ADR-0017 already created `events_event` and its child tables. Several
requested fields had no home (subcategory, severity level, first-seen,
last-updated, event country, evidence, confidence). The owner asked not to be
consulted on details, so the choices below were made and recorded here.

## Decision

1. **One Pydantic model, `CanonicalEvent`, is the format.** It lives in
   `worldnexus.modules.events.schemas`; the specification is
   [canonical-events.md](../architecture/canonical-events.md). It carries
   `schema_version = "1.0"`.
2. **Raw and canonical stay apart.** Provider payloads stay verbatim in
   `sources_source_record`; canonical events reference them by
   `(source_slug, external_id)` and are linked through `events_event_source`.
   Normalization never writes to the raw layer.
3. **Validation is strict and never repairs.** Unknown fields are rejected,
   timestamps must carry a zone and are converted to UTC, and each
   cross-field rule has a stable error code. Failures become
   `ValidationIssue` lists, the shape used for quarantine.
4. **Taxonomy: ten fixed top-level categories with fixed subcategories,**
   defined in `taxonomy.py` and seeded by migration `0003`. This amends
   ADR-0017's "tables ship empty": the taxonomy is WorldNexus's own
   vocabulary, not world data, so seeding it does not conflict with ADR-0010.
   A composite foreign key keeps an event's subcategory inside its category.
5. **Severity** gets a canonical `severity_level` after the OASIS CAP 1.2
   scale (`unknown`, `minor`, `moderate`, `severe`, `extreme`). When the 0–1
   score is known, the level must be its quarter band; the database checks it.
6. **Status** gains `resolved`. Default listings now hide only `retracted`
   events (they previously showed only `active` ones); the partial index
   follows (`ix_events_event_visible_occurred_at`).
7. **Timestamps:** `first_seen_at` (first ingestion) and `last_updated_at`
   (last change at the source) are separate from the row's `created_at` /
   `updated_at`.
8. **Country** is an event-level `country_id`, separate from the point, so
   country-level events need no invented coordinates.
9. **Evidence** is a new table, `events_event_evidence`: URI pointers with
   kind, title, publisher, retrieval time, content hash and the optional
   source record they came from. Material is cited, not copied.
10. **Confidence** is typed columns on `events_event` (score, level, method,
    rationale, model name, assessed-at), all-or-nothing, with AI assessments
    required to name their model (ADR-0010). JSONB was avoided because the
    shape is fixed.
11. **Storage resolves, never guesses.** `record_canonical_event` writes an
    event only if its category, countries and (valid) source records all
    exist; otherwise it raises `UnresolvedReferencesError` and writes nothing.
12. **Cross-module lookups go through public interfaces.** `sources` and
    `geo` gain small `service.py` modules exported from their `__init__.py`
    (record key ↔ id, country code ↔ id), so `events` never imports their
    models or repositories.

### Note on test fixtures

CLAUDE.md asks that fixtures "come from recorded real responses with a
capture note". That rule is about provider responses used in connector
contract tests. The canonical-format tests need invalid and edge-case records
that no real response would contain, so the owner asked for synthetic
fixtures. They live in `apps/api/tests/fixtures/synthetic_events.py`, are
marked `SYNTHETIC TEST DATA` and use `FIXTURE:` titles, `fixture` source
slugs, ISO user-assigned country codes (`XA`–`XZ`), RFC 2606 `example.*` URIs
and Wikidata's sandbox item. Connector contract tests still use recorded
real responses.

## Consequences

- Connectors have one target to produce, and one validation path that
  produces quarantine reasons.
- `events_event` grows eleven columns and the schema has sixteen tables.
- Taxonomy changes need a migration plus a code change; a test keeps the two
  in step.
- Events naming a country cannot be stored until `geo_country` is loaded from
  a documented source (Phase 3, or earlier if a connector needs it).

## Alternatives considered

- **Subcategory as free text or JSONB:** no integrity, and the globe filters
  need a fixed list.
- **Store the taxonomy only in code (varchar + CHECK):** simpler, but would
  discard the existing `events_category` table and its foreign keys.
- **Confidence and severity as JSONB:** flexible but unenforceable; the
  fields are known now.
- **Infer a point from the country for country-level events:** would invent
  coordinates, which ADR-0010 forbids.
- **Copy raw fields into `attributes`:** duplicates the raw layer and blurs
  what the provider said with what WorldNexus normalized.
