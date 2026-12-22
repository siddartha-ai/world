# Performance

## Benchmark

`apps/api/tests/perf/benchmark.py` measures the read API on a realistic
volume without touching real data:

```bash
cd apps/api
uv run python -m tests.perf.benchmark --events 200000 [--explain] [--keep | --reuse]
```

It creates a separate database (`<DATABASE_URL db>_perf`), applies the
migrations, inserts N events labelled `SYNTHETIC perf event` from a
`synthetic-perf` source (with locations, origin records and source links,
spread over 90 days), runs `ANALYZE`, then calls 13 endpoints in-process five
times each and prints the median. `--explain` prints `EXPLAIN (ANALYZE,
BUFFERS)` for every statement slower than 50 ms. The database is dropped
afterwards unless `--keep`; `--reuse` measures a kept one again. The rows are
for query planning only: they are never shown as data, and nothing is written
to the development database.

## Results (2026-12-19)

200,000 synthetic events, PostgreSQL 18 + PostGIS 3.6 in Docker, 4 vCPU
sandbox, API in-process (no network), median of 5 requests, milliseconds.
Timings on other machines will differ; the relative change is the point.

| Request | Before | After | Change |
|---|---:|---:|---|
| events list, 24 h | 14.6 | 13.3 | |
| events list, 30 days | 14.2 | 11.3 | |
| events list, page 2 | 14.3 | 11.6 | |
| events by country | 22.2 | 17.8 | |
| events search (`?q=`) | 113.0 | 12.4 | trigram indexes |
| globe points, 24 h (2,000 markers) | 259.0 | 50.1 | plain-column query |
| globe points, 7 days (2,000 markers) | 232.6 | 87.8 | plain-column query |
| dashboard stats, 24 h | 60.9 | 43.9 | |
| categories | 5.6 | 3.9 | |
| timeline, 30 days | 75.4 | 48.6 | |
| country activity, 30 days | 10.1 | 8.3 | |
| country profile, 30 days | 74.7 | 58.1 | |
| news feed | 4.2 | 4.4 | |

Added later: the intelligence briefing (`/analysis/briefing`), measured on
2026-12-22 with the same 200,000 synthetic rows on another machine: 89 ms for
24 hours and 396 ms for 30 days (the stats request took 72 ms there). It ranks
every event in the window, so its cost grows with the window; the dashboard
asks for it once a minute.

Unmarked differences are run-to-run noise and cache warmth.

## What changed, and why

- **Text search:** `?q=` is a substring match (`ILIKE '%…%'`) on title and
  description, which no B-tree can serve, so it scanned the table. Migration
  0013 adds GIN trigram indexes (`pg_trgm`) on both columns: 113 ms to 13 ms.
  The cost is slower inserts and some disk, acceptable for an ingest rate of a
  few thousand events per poll.
- **Globe points:** the query loaded full ORM objects for 2,000 events and their
  2,000 source records only to read a few columns. Profiling showed object
  construction, not SQL, dominated. It now selects plain columns and the origin
  source's slug in SQL: 259 ms to 50 ms.
- **Provenance:** loading source records for attribution no longer fetches the
  raw `payload` JSON (which for real GDELT rows is far larger than the
  synthetic one), in every endpoint that attributes sources.
- **Web bundle:** React and React Router, and the other always-needed
  libraries (TanStack Query, Radix, floating-ui, lucide, tailwind-merge,
  openapi-fetch), are now separate chunks. The app's own entry chunk went from
  560 kB to 49 kB (15 kB gzipped), so a deploy invalidates only that, and
  browsers keep the 314 kB and 210 kB framework chunks cached across releases.
  globe.gl, three.js and React Flow stay in lazily loaded chunks that the
  first page does not preload. Hashed assets are served with
  `Cache-Control: immutable`, the HTML with `no-cache`.

## Already in place (reviewed)

- **Indexes:** every list filter has one: `occurred_at` (all and visible-only),
  `(category_id, occurred_at)`, `(first_seen_at, id)` for the stream, GIST on
  locations, GIN on enrichment country codes, and the unique partial index on
  primary locations used for globe joins. The benchmark plans use them.
- **Pagination:** every list is keyset-paginated on `(occurred_at, id)` with
  bounded `limit`; nothing loads all events. Globe points are capped (2,000 by
  default) and report `total` and `truncated`. The CSV export caps at 10,000.
- **Globe rendering:** markers are aggregated per screen-space grid cell when
  zoomed out, which bounds WebGL objects and hover hit-tests; pixel ratio is
  capped; the globe code is loaded only on pages that show it, and a list
  view exists without WebGL ([globe.md](../frontend/globe.md)).
- **Fewer requests:** TanStack Query defaults to a 30 s stale time and no
  refetch on window focus; live views refresh once a minute; reference data
  (categories, countries) is cached for an hour; Scenario Lab results are
  cached for the session because the models are deterministic.
- **Connection pooling:** each API process keeps a pool (`DB_POOL_SIZE` 5,
  `DB_MAX_OVERFLOW` 10, recycled every 30 minutes); Celery tasks open
  short-lived connections. Size the pool so
  `API containers × (pool + overflow) + workers × concurrency` stays under
  PostgreSQL's `max_connections` (100 by default in the compose file).
- **Images:** the production API image installs only runtime dependencies
  (376 MB, most of it the Python base and PostGIS/geo wheels); the web image is
  Caddy plus the static bundle (97 MB).

## Not done, on purpose

- **No Redis response cache.** At 200,000 events the slowest endpoint answers
  in under 90 ms, and live views refresh only once a minute per open tab. A
  cache would add invalidation and stale reads for no measured benefit. Revisit
  with the benchmark when an endpoint passes ~250 ms at real volume; the stats,
  timeline and country profile aggregates are the first candidates.
- **No table partitioning.** Worth considering past tens of millions of events.
