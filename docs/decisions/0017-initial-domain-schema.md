# ADR-0017: Initial domain schema

- **Status:** Accepted (decision 1's "tables stay empty" amended by [ADR-0018](0018-canonical-event-format.md): the event taxonomy is seeded)
- **Date:** 2026-12-18
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

The project owner asked for the database architecture to be built now: 15
tables (users, countries, sources, source records, events, event locations,
event categories, event sources, entities, event entities, event
relationships, ingestion runs, event summaries, claims, claim evidence), with
UUID keys, UTC timestamps, PostGIS geography points, GiST and B-tree indexes,
provider-unique identifiers, explicit delete behaviour, sparing JSONB,
database-enforced integrity, repository classes, migrations and tests.

This conflicts with two standing rules, which is why it is recorded here:

- CLAUDE.md rule 5 and ADR-0002 create modules "when their roadmap phase
  begins". Most of these tables belong to Phase 2 (`sources`, `events`),
  Phase 3 (`geo`), Phase 7 (`analysis`) and Phase 8 (`identity`).
- ADR-0002 allows cross-module foreign keys only into `events` and `geo`, but
  ADR-0010 requires every event and claim to be traceable to a source record,
  which is a foreign key into `sources`.

## Decision

1. **Pull the schema forward, not the features.** The five modules get
   `models.py` and `repository.py` (plus an `__init__.py`) now. Routers,
   services, schemas, tasks and connectors still arrive with their phase.
   Tables stay empty: no seed or demo data is shipped (ADR-0010).
2. **Table names keep the `<module>_<entity>` convention.** The requested
   names map to: `identity_user`, `geo_country`, `sources_source`,
   `sources_source_record`, `sources_ingestion_run`, `events_category`,
   `events_event`, `events_event_location`, `events_event_source`,
   `events_entity`, `events_event_entity`, `events_event_relationship`,
   `analysis_event_summary`, `analysis_claim`, `analysis_claim_evidence`.
3. **`sources` joins the shared spine** (amends ADR-0002 rule 2):
   cross-module foreign keys may point into `events`, `geo` and `sources`.
   ORM relationships never cross modules; cross-module links are foreign-key
   columns declared by table name, so no module imports another's models.
4. **Event locations are `geography(Point, 4326)`** (amends ADR-0005, which
   said `geometry`). Distances and radius queries are in metres on the
   spheroid without casts. Two GiST indexes: one on the geography column
   (radius, nearest neighbour) and one on `(location::geometry)` for lat/lon
   bounding boxes, including boxes that cross the antimeridian. PostGIS
   silently wraps out-of-range coordinates on input, so ranges are validated
   in `worldnexus.db.spatial` before a point reaches the database.
5. **Provenance through `events_event_source`.** An event can be reported by
   several source records; exactly one has role `origin` (partial unique
   index). This replaces the single `source_id`/`external_id` sketched in
   ARCHITECTURE.md §5.2. `(source_id, external_id)` is unique on
   `sources_source_record`, which is where provider identifiers live.
6. **Keys and time.** Primary keys are UUID v7 from PostgreSQL 18's
   `uuidv7()`. All timestamps are `timestamptz`; every connection sets
   `timezone=UTC`; `created_at` defaults to `now()` and `updated_at` is set
   by a `set_updated_at` trigger, so it holds for raw SQL writes too.
7. **Integrity lives in the database.** Enumerations are `varchar` plus a
   named CHECK constraint (cheaper to evolve than native enums). Other CHECKs
   cover formats (slugs, ISO codes, Wikidata ids, language tags, SHA-256
   hashes, http(s) URLs), non-blank text, ordered time ranges, `[0, 1]`
   scores, run state consistency, quarantine reasons, and "AI output names its
   model and prompt version".
8. **Delete rules.** `CASCADE` for rows that only describe their parent
   (locations, links, summaries, claims, evidence). `RESTRICT` where deletion
   would destroy provenance or meaning (a source with records, a record cited
   by an event or claim, a category in use). `SET NULL` for optional context
   (country, ingestion run, a claim's summary, an entity mention's record).
9. **JSONB only for variable structure:** a record's raw `payload`, its
   `validation_errors`, and an event's category-specific `attributes`. Lists
   of strings use `text[]`.
10. **Foreign-key names** drop the referred table
    (`fk_<table>_<column>`) so they stay under PostgreSQL's 63-character
    limit and readable in error messages.
11. **GeoAlchemy2** (already named in ADR-0004) becomes a runtime dependency
    for the geography column type.

## Consequences

- Phase 2 starts with its tables in place; Phases 3, 7 and 8 inherit a
  schema they did not design, and may change it with ordinary migrations.
- The import-contract check planned for Phase 2 must allow `sources` as a
  spine target. A unit test already checks the foreign-key rule on the
  metadata.
- Countries have no boundary geometry yet; that arrives with Phase 3 and a
  documented boundary source. Users have no credential column; the auth
  method is decided in Phase 8.
- Integration tests create and drop their own databases, so the database
  user needs `CREATEDB` (the compose user is a superuser).

## Alternatives considered

- **Only build Phase 2 tables now:** follows the roadmap literally, but
  ignores an explicit request from the project owner.
- **Unprefixed table names (`users`, `events`):** matches the request
  wording, but hides module ownership that the architecture relies on.
- **`geometry` columns as in ADR-0005:** cheaper planar operations, but
  every distance query would need a cast and the request asked for geography.
- **Native PostgreSQL enums:** stricter typing, but adding or removing values
  needs `ALTER TYPE` outside a transaction block in some cases.
- **`onupdate` in SQLAlchemy only:** misses writes made with plain SQL.
