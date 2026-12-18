# Event enrichment and deduplication

How WorldNexus turns stored canonical events into enriched, deduplicated,
grouped reports. Decision record: [ADR-0021](../decisions/0021-enrichment-and-deduplication.md).
Code: `apps/api/src/worldnexus/modules/events/` (`enrichment.py`, `dedup.py`,
`processing.py`) and `modules/geo/iso3166.py`.

## Where it runs

```
ingestion run (ADR-0020), per record
  store raw record ──▶ create / update / retract event ──▶ history: created | updated | retracted
                                    │                        last_seen_at moved on
                                    ▼  (own savepoint; a failure is recorded, the event stays)
                         process_event
                           1. enrich           ──▶ events_event_enrichment   history: enriched
                           2. find candidates
                           3. compare each     ──▶ events_dedup_decision     history: deduplicated
                           4. group            ──▶ events_event_cluster(_member)
                                                                             history: cluster_*
  unchanged record ──▶ last_seen_at of the event and its group moved on (no history row)
```

Events stored before this pipeline existed, or enriched by an older version:

```bash
make ingest ARGS=enrich            # python -m worldnexus.ingest enrich
make ingest ARGS="enrich --stale"  # also events from an older enrichment version
```

The run statistics in `sources_ingestion_run.stats` gain `events_enriched`,
`events_grouped` and `enrichment_failed`.

## 1. Enrichment

`enrich(event)` is a pure function: no database, network, clock or model.
It never changes the event; derived values go to `events_event_enrichment`
with how each was derived (`details`).

| Feature | What it does | Stored as |
|---|---|---|
| ISO country codes | Every country identifier the event carries is normalized to ISO 3166-1 alpha-2: the event's and its entities' `country_code`, GDELT CAMEO actor country codes (ISO alpha-3), GDELT actor names that are country names, the place name, and names in the title or description. Codes are read only in their own format; FIPS 10-4 codes (GDELT locations) are never read as ISO; ambiguous names are skipped; unresolved values are noted. | `country_codes`, `details.countries` (each with its method), `details.notes` |
| Location | The event's country is the source's `country_code`, else the country its place name names: last part first ("…, Ukraine", "…, CA" for a US state, "…, MX"), then the only country named anywhere in it ("south of the Fiji Islands"). A mismatch with the source's country is flagged. Text mentions never place an event. | `primary_country_code`, `primary_country_method`, `details.location.issues` |
| Latitude/longitude | Range and finiteness checked again; `(0, 0)` is suspect (a failed geocode). Country-precision points are valid for display but not used as proximity. | `location_status`, `usable_for_proximity` |
| Category | The provider's category and subcategory are kept. A missing subcategory is identified when exactly one subcategory name of the event's category appears in its title. | `subcategory`, `subcategory_method` (`source` or `rule`) |
| Entities | Organizations and groups the source names, GDELT actor names that are not countries, people the source names, and named places from the place name (distance prefixes like "10 km SSW of" and trailing country names removed). | `organizations`, `persons`, `named_locations` |
| Title | Accents removed, casefolded, punctuation as spaces. Tokens drop a few English stopwords and the words of the place name (proximity measures place). | `normalized_title`, `title_tokens`, `title_key` (SHA-256) |
| Fingerprint | SHA-256 of `v1`, category, subcategory, normalized title, UTC day (day-precision) or hour, and a ~11 km grid cell (~111 km for regions) or the country. | `fingerprint` |
| Identifiers | Source record keys (`record:<slug>/<id>`) and provider cross references (`attributes.cross_reference_ids`, e.g. `usgs:ci40123456`). Evidence URLs are not identifiers. | `identifiers` |
| Time precision | A day when the source says so (GDELT `occurred_at_precision: day`) or the event spans exactly one UTC day from midnight (daily forecasts). | `day_precision` |

## 2. Candidates

Enriched, non-retracted events of the **same category** whose `occurred_at`
lies within the time window of the event's matching rule, and that

- lie within 100 km (the largest matching radius) of its point (PostGIS
  `ST_DWithin` on the GiST index), when it has a point usable for proximity, **or**
- share its title key, **or** one of its provider identifiers, **or**
- share a country, **only** when it has no usable point (so the decision can
  say why they were not grouped).

At most 25, nearest in time first.

## 3. Deciding

`compare(subject, candidate)` measures:

| Signal | Measure |
|---|---|
| Title | Jaccard similarity of title tokens; exact normalized-title equality |
| Proximity | Great-circle distance; score `1 - d / radius`. Radius by the coarser precision: 25 km exact or city, 100 km region (earthquakes: 100 km exact). None if either point is missing, suspect or country-precision. |
| Time | Instants: `1 - Δt / tolerance` (earthquakes 2 min, default 3 h). Day precision: 1 on the same day, 0.5 a day apart, within the rule's day tolerance (weather 0, default 1). |
| Actors | Jaccard similarity of organization and person names, when both name some; zero overlap is an *actor conflict*. Countries and places are never actors. |
| Identifiers | Shared provider identifiers |
| Score | Weighted average of the available title (0.35), proximity (0.25), time (0.20) and actor (0.20) scores |

Rules, first match wins:

| # | Rule | Outcome | Grouped |
|---|---|---|---|
| 1 | Different category; different subcategory (both known); outside the time tolerance; farther apart than the radius | `distinct` (`blocked_*`) | no |
| 2 | Shared provider identifier | `duplicate` (`shared_identifier`) | yes |
| 3 | Same normalized title, within time and radius, no actor conflict | `duplicate` (`same_title_time_place`) | yes |
| 4 | Score ≥ 0.70, title similarity ≥ 0.5, proximity confirmed, no actor conflict | `near_duplicate` (`weighted_score`) | yes |
| 5 | Score ≥ 0.50 | `possible_duplicate` (`needs_review`) | no |
| 6 | Otherwise | `distinct` (`low_similarity`) | no |

Every decision is stored in `events_dedup_decision` with its outcome, rule,
score, all signals and a sentence of rationale. The format, for example:

- `same normalized title, on the same day, 0.0 km apart`
- `score 0.82 >= 0.7: title similarity 0.60, 4.9 km apart, 30 s apart`
- `score 0.56: title similarity 0.00, 0.0 km apart, on the same day; not grouped because titles differ and score below 0.7 (both mention US; a shared country alone is never evidence of the same event)`

**Same country is never enough.** A country is not proximity (country-precision
points are excluded) and not an entity, so two reports that share only a
country can at most be a `possible_duplicate`, which is never grouped.

## 4. Grouping

- Every processed event is in exactly one cluster (`events_event_cluster`),
  alone or with its duplicates. Each report stays its own event with its own
  source records; nothing is merged or deleted.
- A new report joins the cluster of its strongest grouping decision
  (duplicate before near duplicate, then score). The membership row points at
  that decision.
- Clusters are not merged transitively: a report that matches reports in two
  clusters joins one, and the other match is still recorded.
- After an update, a report that still matches a member of its cluster stays
  (`cluster_kept`); otherwise it leaves for a cluster of its own
  (`cluster_left`) and may join another. A retracted report leaves its group.
- A cluster keeps `report_count`, `first_occurred_at`, `first_seen_at`,
  `last_seen_at` and a representative (the earliest-seen member).

## 5. Last seen and history

- `events_event.last_seen_at`: when a record of the event was last received,
  changed or not. `first_seen_at` never moves; `last_updated_at` moves only when
  the record changed. The cluster's `last_seen_at` is the latest of its members.
- `events_processing_step`: append-only history per event with the pipeline
  version (`e1.d1`), the ingestion run and a summary, e.g.
  `countries US (event in US, from place_name); location valid; subcategory earthquake (source); 0 organization(s); 1 named location(s)`.

## Limits

- English names only; no NER, no organization gazetteer, no reverse geocoding
  against boundaries (Phase 3 `geo`).
- Words that are also country names ("Chad", "Turkey") are matched in free text;
  such mentions are recorded as weak `text` evidence only.
- Two providers ingesting one event at the same instant may produce two
  clusters until either report is updated or reprocessed.
- Tolerances are first estimates per source precision; they are constants in
  `dedup.py` (`MATCH_RULES`) and changing them bumps `DEDUP_VERSION`.
