# ADR-0020: Ingestion pipeline and the first three providers

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

The project owner asked for the first real ingestion pipeline with three
providers: GDELT for global news discovery, USGS for earthquakes and
Open-Meteo for weather. Requirements: individual async provider clients,
validated responses, normalization into canonical events, raw records stored
and linked to events, UTC timestamps, original URLs preserved, independent
failure handling, run statistics, no duplicates, respect for rate limits and
terms, Celery tasks for scheduled ingestion, no provider calls on frontend
requests, a manual development command, integration tests on mocked
responses plus a few optional live smoke tests, and never a fake event when a
provider returns no data. The owner asked not to be consulted on details, so
the choices below were made and recorded here. This pulls GDELT (roadmap
Phase 3) and Open-Meteo (Phase 4) forward into Phase 1/2 work, as the owner
asked; no `news` or `weather` module is created.

## Decision

1. **The pipeline lives in the `events` module** (`modules/events/ingestion.py`),
   because everything it writes ends as canonical events and `events` may
   import `sources` but not the reverse. Source bookkeeping (registry row,
   runs, raw records) is a `sources` service (`modules/sources/ingestion.py`)
   exported through `worldnexus.modules.sources`. The three connectors live in
   `modules/events/connectors/`; providers whose class is defined there are the
   "event providers" the pipeline and the scheduler run.
2. **One run per provider per poll**, in this order: skip if disabled or not
   configured; take a Redis lock `worldnexus:ingest:lock:<slug>` (skip if
   held); upsert the `sources_source` row from metadata; open a run whose
   window starts at the last successful run's `window_end`; `collect`; store
   records; close the run. A provider error (HTTP, timeout, invalid response,
   spent budget, or a crash in provider code) **fails only that run**: it is
   recorded in `error_message` and returned, never raised, and a failed run
   does not move the window.
3. **Raw records** are stored verbatim, de-duplicated by
   `(source_id, external_id)`. A record whose SHA-256 content hash and status are
   unchanged is skipped (`records_unchanged`); a changed one is updated in
   place. Rejected records are stored `quarantined` with their issues. Each
   record is written in a savepoint so one failure cannot undo the others.
4. **Events:** a record is the `origin` of at most one event, now enforced by a
   unique partial index (`uq_events_event_source_origin_record`, migration
   0004). New record → `record_canonical_event`; changed record →
   `update_canonical_event` (keeps `first_seen_at`, rewrites location, entities
   and evidence, only ever adds source links); a record that no longer
   describes an event (USGS `deleted`, a forecast that lost its hazard) →
   the event is `retracted`, never deleted. A provider declares `OutT` as
   `CanonicalEvent | None` and returns `None` for valid records that describe
   no event; the record is still stored and nothing is invented for it.
   Unresolved references quarantine the record.
5. **Timestamps:** `first_seen_at` is when WorldNexus first fetched the record.
   The canonical rule `last_updated_at >= first_seen_at` means a source's own
   "updated" time, which is usually earlier than our first fetch, cannot be
   used directly: `last_updated_at` is the later of the two, and the source's
   own time is kept in the raw record (`source_updated_at`) and in
   `attributes.source_updated_at`.
6. **Run statistics:** the existing columns (`records_fetched`, `_created`,
   `_updated`, `_quarantined`) plus a new `stats` JSONB object
   (`records_unchanged`, `events_created`, `events_updated`,
   `events_retracted`, `duration_ms`). A run is `partial` when anything was
   quarantined.
7. **Scheduling:** Celery (ADR-0006) with Redis as broker. `worldnexus.workers.celery_app`
   builds the app; tasks use `shared_task` (`events.ingest_provider`, routed to
   the `ingest` queue; `workers.ping` on `default`). Beat schedules one entry per
   **enabled** event provider every `poll_interval_seconds`, a new optional
   `ProviderMetadata` field overridable with
   `PROVIDER_<SLUG>_POLL_INTERVAL_SECONDS`; entries expire after one interval so
   missed polls do not pile up. `task_acks_late`, prefetch 1, a 15-minute soft
   time limit. New compose services `worker` and `beat` (one beat only).
   Providers are never called from API requests.
8. **Celery tasks run the async pipeline with `asyncio.run`** and the async
   engine, instead of the sync engine ADR-0006 and ARCHITECTURE.md §4.4
   planned. The providers, the HTTP client, the repositories and the canonical
   storage service are all async; a sync copy would duplicate all of them. Each
   task builds and disposes its own engine and Redis client. This supersedes
   the "sync sessions in Celery tasks" rule (CLAUDE.md updated).
9. **Manual command:** `python -m worldnexus.ingest list | run <slug>... | run --all | runs <slug>`
   (`make ingest SOURCE=<slug>`), the same pipeline in-process. It never bypasses
   enablement, budgets or terms.
10. **Providers** (reviews in `docs/data-sources/`):
    - `gdelt-events`: the GDELT 2.0 **Event Database** 15-minute exports, not the
      DOC article API, because only the former has event types and locations
      that map without guessing. Fetched over HTTPS from GDELT's Cloud Storage
      bucket (`storage.googleapis.com/data.gdeltproject.org/...`), integrity
      checked against `lastupdate.txt`. Only CAMEO protest, sanctions, assault,
      fight and mass-violence codes located at city or region level.
    - `usgs-earthquakes`: the real-time GeoJSON summary feeds (USGS's
      recommended interface for polling), default `2.5_day`, every 5 minutes.
      Severity only from PAGER alerts.
    - `open-meteo`: one daily-forecast request for configured places (17 large
      cities by default), hourly. Events only for Open-Meteo's own heavy or
      violent WMO weather codes; no thresholds of our own. Non-commercial terms
      noted; disabled by default like every provider.
11. **Fixtures and live tests.** GDELT fixtures are recorded real responses.
    The sandbox that built this could not reach `earthquake.usgs.gov` or
    `api.open-meteo.com` (network allowlist), so USGS and Open-Meteo tests use
    **labelled synthetic** fixtures following the documented formats. This is
    an open exception to CLAUDE.md §2.2 (*closed 2026-12-20: real USGS and
    Open-Meteo responses were recorded for the v0.1.0 release*), closed by running
    `make record-fixtures` (`pytest tests/live --run-live --record-fixtures`),
    which saves real responses with a `capture.json` note; every capture is
    replayed by `tests/unit/connectors/test_recorded_contracts.py`. Live tests
    are marked `live` and skipped unless `--run-live`.

## Consequences

- Adding a provider that feeds events is still one file plus one entry-point
  line; it is scheduled as soon as it is enabled.
- Re-running a poll is idempotent; duplicates are prevented in code and by
  database constraints.
- GDELT volume is a few thousand events a day and often repeats one real
  event under several ids; clustering is later work.
- A run killed by the hard time limit stays `running`; the next run's window
  still starts from the last successful one, so no data is skipped.
- Raw payload retention is unbounded until a retention policy is chosen.

## Alternatives considered

- **A separate `ingestion` module:** another module only to orchestrate two
  existing ones; `events` already depends on `sources`.
- **Sync SQLAlchemy in Celery (ADR-0006 as written):** would need sync copies
  of the providers, HTTP client and repositories.
- **GDELT DOC 2.0 API:** articles have no event location or type.
- **USGS FDSN event query API:** supports exact windows but USGS points
  real-time applications at the feeds, which are cached and cheaper.
- **Events from Open-Meteo temperature or wind thresholds:** would be our own
  hazard definitions presented as data.
