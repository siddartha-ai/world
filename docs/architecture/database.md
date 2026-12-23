# WorldNexus database

| | |
|---|---|
| Status | **Implemented** (migrations `0002`–`0010`, [ADR-0017](../decisions/0017-initial-domain-schema.md), [ADR-0018](../decisions/0018-canonical-event-format.md), [ADR-0020](../decisions/0020-ingestion-pipeline.md), [ADR-0021](../decisions/0021-enrichment-and-deduplication.md), [ADR-0024](../decisions/0024-intelligence-processing-pipeline.md), [ADR-0025](../decisions/0025-ai-assisted-extraction.md), [ADR-0026](../decisions/0026-grounded-ai-analyst.md), [ADR-0027](../decisions/0027-evidence-and-source-verification.md), [ADR-0028](../decisions/0028-event-correlation-and-knowledge-graph.md)) |
| Canonical event format | [canonical-events.md](canonical-events.md) |
| Engine | PostgreSQL 18 + PostGIS ([ADR-0005](../decisions/0005-postgresql-postgis.md)) |
| Code | `apps/api/src/worldnexus/modules/<module>/models.py` and `repository.py` |
| Migrations | `apps/api/alembic/versions/` |

Tables are named `<module>_<entity>` so you can see which module owns each one.
The tables ship empty except `events_category`, which migration `0003` seeds with
WorldNexus's own event taxonomy (ten categories and their subcategories; ADR-0018),
and `geo_country`, which migration `0005` loads with ISO 3166-1
([iso-3166.md](../data-sources/iso-3166.md); ADR-0021).
All other rows come only from documented sources ([ADR-0010](../decisions/0010-data-provenance.md)).

## Conventions (every table)

- **Primary key** `id uuid`, filled in by PostgreSQL 18's `uuidv7()`. The ids sort by creation time.
- **Timestamps** are `timestamptz` and every connection sets `timezone=UTC`.
  `created_at` defaults to `now()`. Where a table has `updated_at`, the
  `set_updated_at` trigger keeps it current on every `UPDATE`, including raw SQL writes.
- **Enumerations** are `varchar` columns with a named CHECK constraint (`ck_<table>_<column>`).
  The Python `StrEnum`s in each `models.py` list the allowed values.
- **Constraint names** follow `pk_<table>`, `fk_<table>_<column>`, `uq_<table>_<column>`,
  `ck_<table>_<rule>` and `ix_<table>_<column>`. An error message names the exact rule that was broken.
- **Coordinates** are WGS 84 (SRID 4326). Code takes `lat=`/`lon=` keyword arguments, and WKT/GeoJSON order is `lon lat`.
- **Foreign keys** always state their `ON DELETE` rule and always have an index on their leading column.
- **Across modules**, a foreign key may only point into the spine modules `events`, `geo` and `sources`.
  Declarations use the table name; no module imports another module's classes.

## ER diagram

```mermaid
erDiagram
    identity_user {
        uuid id PK
        varchar email "unique on lower(email)"
        varchar display_name
        varchar role "viewer | analyst | admin"
        bool is_active
        timestamptz last_login_at
    }

    identity_api_key {
        uuid id PK
        varchar name
        varchar prefix "unique, public part of the key"
        varchar key_hash "SHA-256 of the key"
        int rate_limit_per_minute "null: default limit"
        timestamptz revoked_at
    }

    geo_country {
        uuid id PK
        char2 iso_alpha2 UK
        char3 iso_alpha3 UK
        char3 iso_numeric UK
        varchar name
    }

    sources_source {
        uuid id PK
        varchar slug UK
        varchar kind "api | feed | dataset | manual"
        varchar license
        text attribution
        text_array allowed_hosts
        int poll_interval_seconds
        int rate_limit_per_minute
        bool is_enabled
    }

    sources_ingestion_run {
        uuid id PK
        uuid source_id FK
        varchar status "running | succeeded | partial | failed"
        varchar task_id UK
        timestamptz started_at
        timestamptz finished_at
        int records_fetched
        jsonb stats
    }

    sources_source_record {
        uuid id PK
        uuid source_id FK
        uuid ingestion_run_id FK
        varchar external_id "unique with source_id"
        text source_url
        timestamptz fetched_at
        varchar content_hash
        jsonb payload
        varchar status "valid | quarantined"
        jsonb validation_errors
    }

    events_category {
        uuid id PK
        varchar slug UK
        uuid parent_id FK
    }

    events_event {
        uuid id PK
        uuid category_id FK "top-level"
        uuid subcategory_id FK "child of category"
        varchar title
        varchar status "active | resolved | retracted"
        timestamptz occurred_at
        timestamptz occurred_until
        timestamptz first_seen_at
        timestamptz last_updated_at
        timestamptz last_seen_at
        varchar severity_level "unknown..extreme"
        numeric severity_native
        numeric severity_normalized "0..1"
        numeric confidence_score "0..1"
        varchar confidence_level
        varchar confidence_method
        uuid country_id FK
        jsonb attributes
    }

    events_event_evidence {
        uuid id PK
        uuid event_id FK
        varchar kind
        varchar uri "unique with event_id"
        varchar content_hash
        uuid source_record_id FK
    }

    events_event_location {
        uuid id PK
        uuid event_id FK
        geography location "Point, 4326"
        varchar precision
        varchar role
        bool is_primary "one per event"
        uuid country_id FK
    }

    events_event_source {
        uuid id PK
        uuid event_id FK
        uuid source_record_id FK
        varchar role "origin | corroborating | update"
    }

    events_entity {
        uuid id PK
        varchar entity_type
        varchar name
        text_array aliases
        varchar wikidata_id UK
        uuid country_id FK
    }

    events_event_entity {
        uuid id PK
        uuid event_id FK
        uuid entity_id FK
        varchar role
        numeric confidence
        uuid source_record_id FK
    }

    events_event_relationship {
        uuid id PK
        uuid from_event_id FK
        uuid to_event_id FK
        varchar relationship_type
        varchar method "source | rule | manual | ai"
    }

    events_event_enrichment {
        uuid id PK
        uuid event_id FK "unique"
        varchar version
        varchar normalized_title
        varchar fingerprint "sha256"
        text_array country_codes
        varchar primary_country_code
        varchar location_status
        text_array identifiers
        jsonb details
    }

    events_event_cluster {
        uuid id PK
        uuid category_id FK
        uuid representative_event_id FK
        int report_count
        timestamptz first_seen_at
        timestamptz last_seen_at
    }

    events_event_cluster_member {
        uuid id PK
        uuid cluster_id FK
        uuid event_id FK "unique"
        uuid decision_id FK
    }

    events_dedup_decision {
        uuid id PK
        uuid event_id FK
        uuid candidate_event_id FK
        varchar outcome "duplicate | near_duplicate | possible_duplicate | distinct"
        varchar rule
        numeric score "0..1"
        jsonb signals
        varchar rationale
        bool grouped
    }

    events_processing_step {
        uuid id PK
        uuid event_id FK
        varchar step
        varchar pipeline_version
        varchar summary
        jsonb details
        uuid ingestion_run_id FK
    }

    analysis_event_summary {
        uuid id PK
        uuid event_id FK
        varchar language
        text summary_text
        varchar producer "ai | human"
        varchar model_name
        varchar prompt_version
        bool is_current "one per event+language"
    }

    analysis_claim {
        uuid id PK
        uuid event_id FK
        uuid summary_id FK
        text statement
        varchar status "unverified | supported | disputed | refuted"
        varchar producer
    }

    analysis_claim_evidence {
        uuid id PK
        uuid claim_id FK
        uuid source_record_id FK
        varchar stance "supports | refutes | context"
        text excerpt
    }

    sources_source ||--o{ sources_source_record : "publishes (RESTRICT)"
    sources_source ||--o{ sources_ingestion_run : "polled by (RESTRICT)"
    sources_ingestion_run |o--o{ sources_source_record : "fetched (SET NULL)"
    events_category |o--o{ events_category : "parent of (RESTRICT)"
    events_category ||--o{ events_event : "classifies (RESTRICT)"
    events_category |o--o{ events_event : "subcategory (RESTRICT)"
    geo_country |o--o{ events_event : "in country (SET NULL)"
    events_event ||--o{ events_event_evidence : "evidenced by (CASCADE)"
    sources_source_record |o--o{ events_event_evidence : "cited in (SET NULL)"
    events_event ||--o{ events_event_location : "located at (CASCADE)"
    geo_country |o--o{ events_event_location : "contains (SET NULL)"
    events_event ||--o{ events_event_source : "reported by (CASCADE)"
    sources_source_record ||--o{ events_event_source : "cited by (RESTRICT)"
    events_event ||--o{ events_event_entity : "involves (CASCADE)"
    events_entity ||--o{ events_event_entity : "appears in (CASCADE)"
    sources_source_record |o--o{ events_event_entity : "mentions (SET NULL)"
    geo_country |o--o{ events_entity : "based in (SET NULL)"
    events_event ||--o{ events_event_relationship : "from (CASCADE)"
    events_event ||--o{ events_event_relationship : "to (CASCADE)"
    events_event ||--o| events_event_enrichment : "enriched as (CASCADE)"
    events_event ||--o| events_event_cluster_member : "grouped by (CASCADE)"
    events_event_cluster ||--o{ events_event_cluster_member : "groups (CASCADE)"
    events_category ||--o{ events_event_cluster : "classifies (RESTRICT)"
    events_event |o--o{ events_event_cluster : "represents (SET NULL)"
    events_dedup_decision |o--o{ events_event_cluster_member : "explains (SET NULL)"
    events_event ||--o{ events_dedup_decision : "subject / candidate (CASCADE)"
    events_event ||--o{ events_processing_step : "history (CASCADE)"
    sources_ingestion_run |o--o{ events_processing_step : "during (SET NULL)"
    sources_ingestion_run |o--o{ events_dedup_decision : "during (SET NULL)"
    events_event ||--o{ analysis_event_summary : "summarised by (CASCADE)"
    events_event ||--o{ analysis_claim : "claims about (CASCADE)"
    analysis_event_summary |o--o{ analysis_claim : "states (SET NULL)"
    analysis_claim ||--o{ analysis_claim_evidence : "backed by (CASCADE)"
    sources_source_record ||--o{ analysis_claim_evidence : "cited as (RESTRICT)"
```

`identity_user` has no relationships yet. Public API keys (`identity_api_key`, ADR-0034) are
issued by operators and deliberately not linked to a user.

## Tables

### identity: who can sign in

**`identity_user`** (requested as *users*). Holds email, display name, role
(`viewer`, `analyst`, `admin`), `is_active` and `last_login_at`. Email is
unique regardless of case (unique index on `lower(email)`) and must look like
`local@domain`. There is no credential column on purpose: the authentication
method is decided in Phase 8, and a password hash that nothing writes would be dead schema.

**`identity_api_key`** (migration 0012, [ADR-0034](../decisions/0034-public-rest-api.md)).
A public API key: an operator-chosen `name`, the unique public `prefix`
(`wnx_<prefix>_...`), the SHA-256 `key_hash` (the key itself is never stored),
an optional `rate_limit_per_minute` and `revoked_at`. No owner or personal data.

### geo: places

**`geo_country`** (*countries*). One row per ISO 3166-1 country: alpha-2,
alpha-3 and numeric codes (each unique, format-checked) and a name. Migration
`0005` loads the 249 ISO 3166-1 countries from Debian iso-codes via `pycountry`
([iso-3166.md](../data-sources/iso-3166.md)), inserting only missing rows. Boundaries are not stored yet; they arrive in
Phase 3 with a boundary dataset. Event locations and entities point here with `SET NULL`.

### sources: where data comes from

**`sources_source`** (*sources*). The source registry: one row per external
provider. It records the provider's `slug` (unique), kind, license, terms
URL, attribution text, `allowed_hosts` (the SSRF allowlist for outbound
fetches), poll interval and rate limit. An enabled source must list at least
one allowed host. A source that still has records or runs cannot be deleted (`RESTRICT`).

**`sources_source_record`** (*source_records*). One item exactly as a
provider published it: the raw `payload` (JSONB), `external_id` (the
provider's own id, **unique per source**), `source_url`, `published_at`,
`source_updated_at`, `fetched_at` and a SHA-256 `content_hash` for change
detection. Re-ingesting the same item upserts this row. A record that fails
validation is kept with `status = 'quarantined'` and its `validation_errors`.
The database requires errors on quarantined rows and forbids them on valid
ones. A record cited by an event or a claim cannot be deleted.

**`sources_ingestion_run`** (*ingestion_runs*). An audit row for each run of an
ingestion job: status, Celery `task_id` (unique), time window, start and
finish times, and counts (fetched, created, updated, quarantined). CHECK
constraints keep each run consistent: a run is `running` exactly when
`finished_at` is null, a failed run has an `error_message`, counts are never
negative, and created + updated + quarantined never exceeds fetched. `stats`
(migration `0004`) is a JSON object of further counters written by the
ingestion pipeline: unchanged records, events created, updated and retracted,
and duration (ADR-0020). If a run is deleted, its records stay, with
`ingestion_run_id` set to null.

### events: what happened, where, involving whom

**`events_category`** (*event_categories*). The event taxonomy, as a tree
(`parent_id`, which may not point at the row itself). A slug such as
`earthquake` is unique. A category that is in use cannot be deleted.

**`events_event`** (*events*). The canonical event
([specification](canonical-events.md)): a top-level category and an optional
subcategory (a composite foreign key `(subcategory_id, category_id) →
events_category(id, parent_id)` keeps the subcategory inside its category),
title (never blank), description, status (`active`, `resolved` or
`retracted`), `occurred_at` and an optional `occurred_until` (which must not
come before `occurred_at`), `first_seen_at`, `last_updated_at` and `last_seen_at` (when any record of
the event was last received, changed or not; neither may come before
`first_seen_at`) and an optional country. Severity is a
canonical `severity_level` plus the source's own scale (`severity_native` +
`severity_unit`) and a 0–1 `severity_normalized`; when the score is set the
level must be its band. Confidence is `confidence_score`, `confidence_level`
(matching the score's band), `confidence_method` and `confidence_assessed_at`,
all set or all null, with an optional rationale and a model name that AI
assessments must give. Category-specific fields go in `attributes`, a JSONB
object. Indexes cover time, category + time, subcategory, country, and
non-retracted events by time.

**`events_event_location`** (*event_locations*). The points of an event,
stored as `geography(Point, 4326)` with a precision (`exact`, `city`,
`region`, `country`), a role (`primary`, `origin`, `affected`, `mentioned`),
an optional elevation, place name and country. A partial unique index allows
at most one `is_primary` point per event; that point is the one drawn on the
globe. There are two GiST indexes, one on `location` (radius and nearest
neighbour) and one on `location::geometry` (lat/lon bounding boxes). Locations are deleted with their event.

**`events_event_source`** (*event_sources*). Provenance. Each row links an
event to a source record that reports it, with role `origin`,
`corroborating` or `update`. The same record can be linked to an event only
once, and each event has at most one `origin`. A source record is the `origin`
of at most one event (`uq_events_event_source_origin_record`, migration `0004`),
so re-ingesting a record can never create a second event.

**`events_entity`** (*entities*). People, organizations, groups, facilities
and products that events involve. It holds type, name, `aliases` (`text[]`),
description, an optional country and an optional Wikidata id (`Q…`, unique),
which is the provider identifier used to merge duplicates.

**`events_event_entity`** (*event_entities*). An entity's role in an event
(`actor`, `target`, `affected`, `mentioned`), with an optional 0–1 confidence
and the source record that says so. A row is unique per event, entity and role.
It is deleted when either the event or the entity is deleted.

**`events_event_relationship`** (*event_relationships*). A directed link:
*from* `duplicate_of` / `part_of` / `caused_by` / `follows` / `related_to`
*to*. It records how the link was made (`source`, `rule`, `manual`, `ai`) and
an optional confidence. An event cannot relate to itself, and a row is unique
per pair and type.

**`events_event_evidence`** (*event evidence*). A web page, bulletin,
document, image or dataset cited for an event by `uri` (http(s) only, unique
per event), with optional title, publisher, `retrieved_at`, SHA-256
`content_hash` and the source record the reference came from (`SET NULL`).
Deleted with its event.

**`events_event_enrichment`** (*event enrichment*). Facts derived from an
event by the enrichment pipeline, one row per event (ADR-0021,
[enrichment.md](enrichment.md)): normalized title, its tokens and SHA-256
`title_key`, the event `fingerprint`, ISO `country_codes`, the event's
`primary_country_code` and how it was found, `location_status` and
`usable_for_proximity`, `day_precision`, a source- or rule-identified
`subcategory`, `organizations`, `persons`, `named_locations`, provider
`identifiers` (GIN-indexed, like `country_codes`), the rationale in `details`
(JSONB) and the pipeline `version`. Derived, never source-stated: the event's
own columns are not changed.

**`events_event_cluster`** (*event clusters*). A group of reports of the same
real-world event: category, representative (earliest-seen) event,
`report_count`, `first_occurred_at`, `first_seen_at`, `last_seen_at`.
**`events_event_cluster_member`** puts each enriched event in exactly one
cluster (unique `event_id`) and points at the decision that put it there
(`SET NULL`). Reports keep their own event and source records.

**`events_dedup_decision`** (*deduplication decisions*). Append-only: every
comparison of an event with a candidate, with `outcome`, the `rule` that
decided, a 0–1 `score`, the measured `signals` (JSONB), a `rationale`
sentence, whether it `grouped` the pair (only duplicates and near duplicates
can), the engine version and the ingestion run.

**`events_processing_step`** (*processing history*). Append-only: one row per
step an event went through (`created`, `updated`, `retracted`, `enriched`,
`deduplicated`, `cluster_created` / `_joined` / `_kept` / `_left`, `failed`)
with the pipeline version, a summary, step `details` (JSONB) and the
ingestion run.

### analysis: derived content, kept apart from source data

**`analysis_event_summary`** (*event_summaries*). The summary text for an
event in one language (BCP 47 tag, at most 20,000 characters), with its
producer (`ai`, `rule` or `human`). A summary not written by a human **must** record `model_name` and
`prompt_version` (CHECK; rule summaries use `worldnexus-rules` and their template version, ADR-0024). Older summaries are kept for audit. A partial
unique index allows one `is_current` summary per event and language.

**`analysis_claim`** (*claims*). A single checkable statement about an event,
optionally taken from a summary, with a status (`unverified`, `supported`,
`disputed`, `refuted`), a producer and an optional confidence. AI claims must
name their model and prompt. If the summary is deleted, the claim stays and `summary_id` is set to null.

**`analysis_claim_evidence`** (*claim_evidence*). A source record cited for
(`supports`), against (`refutes`) or alongside (`context`) a claim, with an
optional quoted excerpt of at most 2,000 characters. A row is unique per claim
and record. A record used as evidence cannot be deleted.

**Processing pipeline tables** (migration `0006`, ADR-0024,
[intelligence-pipeline.md](intelligence-pipeline.md)), all written only by the
pipeline and never over source or event data:

- `analysis_pipeline_cursor`: change-feed position over source records.
- `analysis_processing_job`: one row per `(source_record_id, content_hash,
  pipeline_version)` (unique) with status (`pending`, `running`, `succeeded`,
  `failed`, `dead`, `superseded`), attempts, next attempt time, lock and last error.
- `analysis_stage_run`: every attempt of every stage, with version, status,
  output JSON, error class and message, and timings (CASCADE with the job).
- `analysis_record_content`: the extracted original fields and normalized text
  of a record version; one `is_current` row per record (partial unique index).
- `analysis_classification`: category, subcategory, method, confidence,
  uncertain flag and matched cues per content row.
- `analysis_extracted_entity`: entity type, surface text exactly as written,
  offsets, normalized value, confidence, uncertain flag and method.
- `analysis_evidence_passage`: sentence-aligned passages with offsets, a
  generated `tsvector` (GIN index) and safety flags.
- `analysis_event_link`: typed links between two events (`same_incident`,
  `possibly_same_incident`, `shared_actor`, `co_located`) with rationale; never causal.
- `analysis_extraction_run` (migration `0007`, ADR-0025): how one content row
  was interpreted: `method` (`model` or `rule`), model name, prompt and rules
  versions, event time as written and resolved, uncertain fields, `rejected`
  model items with reasons, fallback reason and token counts. One per content.
- `analysis_statement` (0007): key factual statements verbatim with offsets,
  `modality` (`asserted`, `reported`, `speculative`), attribution, cues and
  whether the rules weakened a model's modality (CASCADE with the run).
- `analysis_analyst_answer` (migration `0008`, ADR-0026): one audit row per
  analyst answer: question, `mode` (`model`, `search`, `no_evidence`), model
  name and prompt version (required in `model` mode), the parsed question,
  retrieved and cited passage ids, insufficient-evidence flag and fallback
  reason. No foreign keys: passage ids stay readable after reprocessing.
- Verification (migration `0009`, ADR-0027): `sources_source.source_type`
  (`primary`, `official`, `news`, `aggregator`, `unknown`); `analysis_claim`
  gains `basis` (`source_reported`, `rule_derived`, `ai_inference`),
  `claim_key` (unique per event while current), `is_current`, report and
  independent-origin counts (independent never above reports), confidence
  rationale, assessment time and version; `analysis_claim_evidence` gains
  `label`, `origin_key`/`origin_note`, `modality`, publication and retrieval
  time, `quality` and `quality_flags`; `analysis_claim_history` keeps one row
  per assessment change (CASCADE with the claim).
- `analysis_event_correlation` (migration `0010`, ADR-0028): a cross-category
  relationship from a driver event to an exposed event (both CASCADE),
  `relation_type`, `label` (`directly_documented`, `strongly_supported`,
  `potential_association`, `hypothesis`), confidence, explanation, evidence
  (JSONB signals), supporting record ids, rule version, `evaluated_at`,
  `expires_at` (after evaluation), `is_active` with `inactive_reason` when
  switched off; unique per ordered pair and relation type; job `SET NULL`.
- `analysis_translation` (migration `0014`, ADR-0039): an English machine
  translation of one content row: identified and model-reported source
  language, target language, translated text, `method` (`model`), model name,
  prompt version, `passed` and the reference-free `checks` (JSONB: numbers
  kept, length ratio, changed, instruction-like), token counts. Unique per
  content and target language; CASCADE with the content. The content row is
  never changed by it.

### scenarios (migration `0011`, ADR-0032)

- `scenarios_scenario`: a saved, hypothetical Scenario Lab run: name, notes,
  `model_key` and `model_version`, `model_spec` (JSONB snapshot of the
  model's parameters, metrics, assumptions and formulas), `horizon`, `inputs`
  (JSONB: value, low and high per parameter), `country_codes` (at most four),
  `industry`, `results` (JSONB: best, base and worst series, summaries and
  the sensitivity table) and SHA-256 `input_hash` and `results_hash`. No
  foreign keys and no `updated_at`: model output is kept apart from
  observations and rows are never updated.

### news (migration `0015`, ADR-0043)

- `news_article`: a news article's headline, outlet, link, `seen_at` (when the
  source read it), `published_at` (what the page claims, optional), `topics` and
  `matches` (JSONB: the theme and headline word behind each topic) and
  `country_codes` (ISO alpha-2, mentioned). Unique by the link's SHA-256.
  `title_key` groups copies of one headline. No article text, no link to events;
  rows are deleted after the provider's retention period (30 days).

## Delete behaviour at a glance

| Rule | Used for |
|---|---|
| `CASCADE` | Rows that only describe their parent: locations, event↔source/entity links, event evidence, relationships, enrichment, cluster memberships, dedup decisions, processing history, summaries, claims, claim evidence |
| `RESTRICT` | Provenance and meaning: a source with records or runs, a record cited by an event or claim, a category in use or with children |
| `SET NULL` | Optional context: country, ingestion run, a claim's summary, the record behind an entity mention or an evidence reference, a cluster's representative, a membership's decision |

## Querying from code

Repositories are the only place SQL is written. They flush but do not
commit, so the caller owns the transaction. Spatial helpers live in
`EventRepository`:

| Method | Uses | Notes |
|---|---|---|
| `list_within_radius(lat=, lon=, radius_m=, filters=)` | `ST_DWithin` on geography | Metres on the spheroid; matches any location of an event |
| `list_in_bbox(BoundingBox(...), filters)` | `ST_Intersects` with `geometry(location)` | `min_lon > max_lon` means the box crosses the antimeridian |
| `nearest(lat=, lon=, filters=)` | KNN `<->` on primary locations | Returns `(event, distance_m)` |

`EventFilter` adds a half-open time window `[start, end)`, a category, a
limit, and whether to include retracted events (resolved events are always included).

Canonical events are written and read with `record_canonical_event` and
`load_canonical_event` from `worldnexus.modules.events`, which map a
`CanonicalEvent` to and from these rows ([canonical-events.md](canonical-events.md)).

PostGIS silently wraps out-of-range coordinates (latitude 95 becomes 85), so
`worldnexus.db.spatial.geography_point` rejects them before they reach the database.

## Testing

`apps/api/tests/integration/db/` creates a fresh database for each test run,
migrates it with Alembic, and runs every test inside a transaction that is
rolled back. It covers model creation, relationships and delete rules, every
CHECK and unique constraint (written with raw SQL so the database, not Python,
does the rejecting), spatial queries and their index use, and migration
upgrade, downgrade and models-match-migration (`alembic check`). Test rows are
labelled `fixture`; country codes come from the ISO user-assigned range (`XA`–`XZ`).
