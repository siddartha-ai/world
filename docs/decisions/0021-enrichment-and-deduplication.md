# ADR-0021: Event enrichment and deterministic deduplication

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

The project owner asked for an enrichment pipeline on top of the ingestion
pipeline (ADR-0020): normalize country identifiers to ISO, resolve locations,
validate latitude and longitude, identify categories, extract organizations,
countries and named locations, generate fingerprints, find and group
duplicate reports, keep every source record, update last-seen timestamps and
record processing history. Deduplication had to be deterministic, based on
normalized titles, provider identifiers, geographic proximity, timestamps and
entity overlap; it must never merge unrelated events because they mention the
same country, and it must store its decisions with their rationale. The owner
asked not to be consulted on details, so the choices below were made and
recorded here. Event clustering was listed as later work in ADR-0020 and as
part of `analysis` (Phase 7) in the roadmap; this is the deterministic, non-AI
part of it, pulled forward. AI-assisted clustering stays in Phase 7.

## Decision

1. **Enrichment is derived data, stored next to the event, never over it.**
   `enrich(CanonicalEvent) -> Enrichment` is a pure function in
   `modules/events/enrichment.py`; its result goes to a new table
   `events_event_enrichment` (one row per event) with how each value was
   derived (`details`, `*_method` columns). The event's own columns, which
   hold what the source said, are not changed. A source-stated fact and a
   derived one stay distinguishable (ADR-0010).
2. **ISO 3166-1 comes from Debian's `iso-codes` through `pycountry`**
   (new runtime dependency, LGPL-2.1; [iso-3166.md](../data-sources/iso-3166.md)).
   Migration 0005 loads the 249 countries into `geo_country` (until now empty,
   ADR-0017). Matching lives in `modules/geo/iso3166.py`: codes are read only in
   their own format, names after Unicode/punctuation normalization, ambiguous
   names ("Korea") are not matched, FIPS 10-4 codes (GDELT locations) are never
   read as ISO, and a short alias list (`Russia`, `Burma`, `Ivory Coast`...) is
   WorldNexus vocabulary whose targets tests check against ISO. US state names
   and postal codes are recognized in place names because USGS uses them.
   Alternatives: hand-typing a country table (data typed in by us, against
   ADR-0017), the CLDR or GeoNames files (larger, more to review), reverse
   geocoding against boundaries (needs Natural Earth, Phase 3).
3. **Locations are resolved from what the event says, not guessed.** The event's
   country is the source's `country_code`, else the country named by the place
   name (`resolve_place_country`). Text mentions in titles and descriptions
   are recorded as weak evidence and never place an event. `(0, 0)` and
   out-of-range points are marked suspect; country-precision points are kept
   for display but never count as proximity.
4. **Categories:** the provider's category is authoritative. A missing
   subcategory may be identified by a keyword rule (exactly one subcategory
   name of the event's own category in its title), stored as `rule`.
5. **Entities:** organizations and groups named by the source, GDELT actor names
   that are not country names, people named by the source, and named places from
   the place name. No NER model and no organization gazetteer: either would
   be guessing or need its own review.
6. **Fingerprint:** SHA-256 of category, subcategory, normalized title, the
   UTC day (day-precision events) or hour, and a grid cell (~11 km; ~111 km for
   regions) or the country. Equal fingerprints mean "same words, same time,
   same place"; the engine compares pairs directly, so cell and hour
   boundaries cannot hide a duplicate.
7. **A deterministic rule-based engine** (`modules/events/dedup.py`) compares a
   report with candidates (same category, inside the time window, near it or
   sharing its title key or a provider identifier; with no usable point,
   sharing a country, only to record why they differ). In order: blocked
   (category, subcategory, time, distance) -> distinct; shared provider
   identifier -> duplicate; same normalized title, time and place with no
   actor conflict -> duplicate; weighted score (title 0.35, proximity 0.25,
   time 0.20, actors 0.20, averaged over the signals available) >= 0.70 with
   title similarity >= 0.5, confirmed proximity and no actor conflict -> near
   duplicate; score >= 0.50 -> possible duplicate (stored, never grouped);
   else distinct. Title similarity ignores the words of the place name, which
   proximity already measures ("Protest in X" vs "Assault in X" share no words).
   Countries are not entities and not proximity, so **a shared country can never
   group two reports**; decisions say so when it is all they share.
   Tolerances are per kind of event (`MATCH_RULES`): earthquakes 2 minutes and
   100 km, weather the same day, default 3 hours or one calendar day, 25 km
   for city or exact points and 100 km for regions.
8. **Provider identifiers** are source record keys plus connector-supplied
   cross references in `attributes.cross_reference_ids`. USGS now supplies every
   network id of an earthquake (`usgs:<id>` from its `ids` field). Evidence URLs
   are not identifiers: one article or forecast URL can describe several
   events.
9. **Grouping:** every enriched event belongs to exactly one
   `events_event_cluster` (alone, or with its duplicates) through
   `events_event_cluster_member`, which points at the decision that put it
   there. A new report joins the cluster of its strongest duplicate or near
   duplicate; clusters are never merged transitively, so a chain of weak
   links cannot pull unrelated reports together. After an update, a report
   that still matches a member stays; otherwise it leaves for a cluster of its
   own. Retracted reports leave their group. Events and source records are
   never merged or deleted. The existing `events_event_relationship` table is
   not used for duplicates, so there is one source of truth.
10. **Decisions and history are append-only:** `events_dedup_decision` stores
    every comparison (outcome, rule, score, signals, rationale, engine version,
    ingestion run); `events_processing_step` stores each step (created, updated,
    retracted, enriched, deduplicated, cluster created/joined/kept/left,
    failed) with the pipeline version (`e<enrichment>.d<dedup>`).
11. **Last seen:** new `events_event.last_seen_at`, moved on whenever a record of
    the event is received, changed or not; the cluster's `last_seen_at` follows.
    Seeing an unchanged record is not a history step (it would add a row per
    record per poll).
12. **Where it runs:** inside the ingestion run, for every created, updated or
    retracted event, in its own savepoint after the event is written. A failure
    is logged, recorded as a `failed` step and counted in the run statistics
    (`events_enriched`, `events_grouped`, `enrichment_failed`); the event stays.
    `python -m worldnexus.ingest enrich [--stale]` processes events stored
    before this change or by an older version. Everything lives in the `events`
    module; `geo` exposes the ISO functions through its public interface.

## Consequences

- GDELT's repeated coding of one event (ADR-0020) is now grouped. On the
  recorded GDELT export (30 events) the engine groups 14 events into 6 groups,
  all by identical title, time and place, and records 8 possible-duplicate
  decisions for review ("Assault" vs "Fight" at one place, and same-title
  reports tens of km apart naming different actors).
- Thresholds and tolerances are constants in one module; changing them bumps
  `DEDUP_VERSION`, and `enrich --stale` reprocesses only on an enrichment
  version change, so a dedup-only change needs a reprocessing step when it
  happens.
- Two providers ingesting reports of one event at the same instant can each
  miss the other's uncommitted row and end in separate clusters; the next
  update of either report, or reprocessing, groups them.
- Each processed event adds a few history rows and up to 25 decision rows;
  retention follows the raw-record retention policy still to be chosen.
- `pycountry` adds about 23 MB to the API image (mostly translations it ships);
  only its English names are used.
- `geo_country` now holds real rows; a newer `pycountry` adds countries only
  through a new migration.

## Alternatives considered

- **Merging duplicates into one event:** loses per-source provenance and makes
  a wrong merge destructive. Grouping is reversible.
- **Probabilistic or ML matching (e.g. Fellegi-Sunter, embeddings):** not
  deterministic or explainable enough for a first engine; ADR-0014 governs AI.
- **Transitive clustering (union-find over all matches):** chains unrelated
  reports through intermediate ones.
- **Using `events_event_relationship (duplicate_of)` as the grouping:** pairwise
  links do not give a group, its count or last-seen time without recursive
  queries.
