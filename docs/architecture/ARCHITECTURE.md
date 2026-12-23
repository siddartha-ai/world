# WorldNexus Architecture

| | |
|---|---|
| Status | Living document. Phase 1 done, Phase 2 in progress. |
| Last updated | 2026-12-18 |
| Owners | WorldNexus maintainers |
| Related | [Roadmap](../roadmap.md), [Decision records](../decisions/README.md), [Data source policy](../data-sources/README.md) |

> **Implementation status.** Phase 1 done, Phase 2 in progress: the local development
> environment, the API factory, settings, health endpoints and Alembic exist.
> The database schema for the `identity`, `geo`, `sources`, `events` and
> `analysis` modules exists (models and repositories; see [database.md](database.md)
> and ADR-0017). The canonical event format, its validation and its storage
> service exist (see [canonical-events.md](canonical-events.md) and ADR-0018).
> The external data provider framework (`BaseProvider`, registry, HTTP client
> with budgets and retries, health, `/api/v1/providers`) exists (ADR-0019,
> [providers.md](../providers.md)); no real provider is registered yet.
> Every section below describes the *target*
> design. Where something is implemented, it is marked **(implemented)**.
> Keep this marker honest: update it in the same change that implements the
> component.

---

## 1. Purpose and scope

WorldNexus is an open-source global intelligence platform. It collects
information about what is happening in the world from public, attributable
sources, normalizes it into a common event model, places it on a 3D globe and
in time, and helps people understand it with AI-assisted analysis.

Information domains, in planned order of delivery:

1. **Global events** (natural hazards, conflicts, incidents, announcements)
2. **News** (articles linked to events and places)
3. **Geospatial context** (places, boundaries, layers)
4. **Weather** (observations, forecasts, alerts)
5. **Financial information** (market indicators, macro data)
6. **Cybersecurity intelligence** (vulnerabilities, advisories, incidents)
7. **AI-powered event analysis** (summaries, clustering, correlation, Q&A)

### 1.1 Goals

- **Trustworthy.** Every datum is traceable to a named source, a URL and a
  fetch time. The platform never fabricates or simulates live data.
- **Spatial and temporal first.** Location and time are first-class on every
  record, so any domain can be shown on the globe and on a timeline.
- **Simple to run.** One `docker compose up` gives a contributor the full stack.
- **Simple to change.** A modular monolith with strict module boundaries keeps
  the codebase understandable for a small team.
- **Open.** Apache-2.0, documented decisions, reproducible builds.

### 1.2 Non-goals (for now)

- Microservices, Kubernetes, multi-region deployment.
- Real-time sub-second streaming. Minute-level freshness is the target.
- Proprietary or paywalled data feeds bundled with the project.
- Building our own LLM. AI analysis uses pluggable external or local models.

### 1.3 Quality attributes (priority order)

1. Data integrity and provenance
2. Security (no leaked credentials, least privilege, safe handling of untrusted feed content)
3. Maintainability (clear boundaries, typed code, tests)
4. Performance on the globe (thousands of features at interactive frame rates)
5. Operability (health checks, structured logs, metrics)

---

## 2. System context

```
                 ┌──────────────────────────────────────────┐
  Users ───────▶ │  Web client (React + globe.gl, browser)  │
                 └───────────────────┬──────────────────────┘
                                     │ HTTPS, JSON (REST /api/v1)
                 ┌───────────────────▼──────────────────────┐
                 │            WorldNexus backend            │
                 │    (FastAPI app + Celery workers/beat)   │
                 │        one codebase, modular monolith    │
                 └──┬───────────────┬───────────────┬───────┘
                    │               │               │
           ┌────────▼───────┐ ┌─────▼─────┐  ┌──────▼──────────────┐
           │ PostgreSQL     │ │  Redis    │  │ External sources    │
           │ + PostGIS      │ │ broker,   │  │ (public feeds/APIs, │
           │ system of      │ │ cache,    │  │  AI model providers)│
           │ record         │ │ locks     │  └─────────────────────┘
           └────────────────┘ └───────────┘
```

External sources are pulled by background workers on a schedule. The web
client never calls third-party data sources directly; it only talks to the
WorldNexus API. That keeps credentials server-side and gives one place to
enforce attribution, rate limits and caching.

---

## 3. Containers (runtime processes)

All backend processes run the **same Python package** (`worldnexus`) with
different entry points (the optional `mcp` process is the exception: a small
separate client package that talks to the API over HTTP). This is what makes it a monolith: one codebase, one
version, one deployable image, several process roles.

| Process | Entry point (planned) | Responsibility |
|---|---|---|
| `api` | `uvicorn worldnexus.main:create_app --factory` | HTTP API, request validation, auth, read models for the UI **(implemented: dev service in docker-compose.yml)** |
| `worker` | `celery -A worldnexus.workers.celery_app worker -Q ingest,default` | Ingestion, normalization, enrichment, AI analysis jobs **(implemented: ingestion, ADR-0020)** |
| `analysis-worker` | `celery -A worldnexus.workers.celery_app worker -Q analysis` | Intelligence processing pipeline and later AI jobs, isolated from ingestion **(implemented, ADR-0024)** |
| `beat` | `celery -A worldnexus.workers.celery_app beat` | Schedules periodic ingestion jobs (single instance) **(implemented: one entry per enabled event provider, plus `analysis:pipeline` and `live:refresh` for the globe's live layers, ADR-0043)** |
| `mcp` | `worldnexus-mcp` (separate package `apps/mcp`, stdio) | Optional read-only MCP server for AI assistants; a client of the public API with no database access, started by the assistant (compose profile `tools`) **(implemented, ADR-0035, [mcp.md](../api/mcp.md))** |
| `web` | Vite dev server (dev) / static files served by Caddy (prod) | Browser application **(implemented: dev server in docker-compose.yml; production image with Caddy as HTTPS reverse proxy, ADR-0037)** |
| `desktop` | Electron app (separate package `apps/desktop`, on the user's computer) | Optional desktop client: the same web build in a window, `/api` forwarded to a configured server with the API key from the OS credential store, native notifications, update notices **(implemented, ADR-0042, [desktop](../desktop/README.md))** |
| `db` | `imresamu/postgis:18-3.6-trixie` (multi-arch, [ADR-0015](../decisions/0015-local-dev-environment.md)) | PostgreSQL 18 with PostGIS **(implemented in docker-compose.yml)** |
| `redis` | `redis:8.12-alpine` | Celery broker and result backend, cache, distributed locks **(implemented in docker-compose.yml)** |

Production deployment **(implemented, [ADR-0037](../decisions/0037-production-deployment-and-observability.md),
[docs/deployment](../deployment/README.md))**: `docker-compose.prod.yml` runs
the same processes from two production images on one host, with Caddy in
front (HTTPS, security headers, only `/api/*` proxied), a one-shot `migrate`
job as the schema owner, and the API and workers as a role without DDL rights.
The backend is stateless apart from Postgres and Redis, so the same images run
on container platforms with managed databases.

---

## 4. Backend architecture

### 4.1 Modular monolith

The backend is divided into **modules**, one per bounded context. A module
owns its database tables, its business rules and its HTTP routes. Modules
talk to each other only through each other's **public interface**, never
through each other's tables or internal files.

Planned modules (created only when their roadmap phase starts). Exception:
the tables and repositories of `identity`, `geo`, `sources`, `events` and
`analysis` were created early at the project owner's request
([ADR-0017](../decisions/0017-initial-domain-schema.md)) **(schema implemented)**;
their routes, services and tasks still arrive with their phase:

| Module | Owns | Phase |
|---|---|---|
| `sources` | Source registry: name, URL, license, terms, polling schedule, health | 2 |
| `events` | Canonical `Event` model, de-duplication **(implemented: enrichment, deterministic deduplication and grouping, ADR-0021; read API with search, filters, cursor pages, GeoJSON points, dashboard stats, related reports and source options, ADR-0029; replay timeline with source coverage and CSV export, ADR-0033, [historical-replay.md](historical-replay.md); earthquake, weather and news feeds and a server-sent event stream, ADR-0034, [public-api.md](../api/public-api.md))**, spatial queries | 2 |
| `news` | Articles **(implemented: headlines by topic with the reason for each match, 30-day retention, ADR-0044, [domains.md](../frontend/domains.md))**, publishers, article ↔ event links | 3 |
| `geo` | Places, admin boundaries, gazetteer, reverse geocoding, map layers | 3 |
| `weather` | Observations, forecasts, weather alerts (alerts from GDACS and the US National Weather Service are already ingested as events, ADR-0044) | 4 |
| `markets` | Instruments, indicators, time series | 5 |
| `cyber` | Vulnerabilities (CVE), advisories, exploited-in-the-wild flags (CISA's known exploited vulnerabilities and the NVD's new critical ones are already ingested as events, ADR-0044) | 6 |
| `analysis` | AI summaries, clustering, correlation, Q&A with citations **(implemented: processing pipeline with rule-based classification, entities, relationships, evidence passages and cited summaries; optional model interface; admin API; ADR-0024, [intelligence-pipeline.md](intelligence-pipeline.md); AI-assisted extraction with verification and an evaluation set, ADR-0025, [extraction-evaluation.md](extraction-evaluation.md); grounded Q&A analyst with validated citations, ADR-0026, [ai-analyst.md](ai-analyst.md); evidence and source verification with independent origins, labels and claim history, ADR-0027, [evidence-verification.md](evidence-verification.md); cross-category event correlation with labels, explanations, expiry and a knowledge graph API and view, ADR-0028, [event-correlation.md](event-correlation.md); intelligence briefings of the notable events in a window, with findings from plugin tools, [briefings.md](briefings.md); country intelligence profiles with sourced sections, timelines and comparison, ADR-0030, [country-profiles.md](country-profiles.md); the Global Impact Graph of events, countries, organizations and industries with evidence classes and progressive loading, ADR-0031, [impact-graph.md](impact-graph.md); multilingual intelligence with language identification, country names in six more languages and optional labelled machine translations kept apart from the original, ADR-0039, [multilingual.md](multilingual.md))** | 7 |
| `scenarios` | Hypothetical what-if scenarios from deterministic, versioned models, kept apart from observations **(implemented: five models, best/base/worst cases, sensitivity, saved reproducible runs, ADR-0032, [scenario-lab.md](scenario-lab.md))** | 7 |
| `risk` | Descriptive risk indicators from stored events, never forecasts **(implemented: activity against a usual range with source coverage, severity mix with intervals, concentration, dependencies reported unavailable, evaluated on a recorded USGS catalogue, ADR-0041, [risk-intelligence.md](risk-intelligence.md))** | 7 |
| `identity` | Users, API keys, roles (only once there is something to protect) **(implemented: optional public API keys, hashed, with per-key limits and revocation, ADR-0034, [public-api.md](../api/public-api.md))** | 8 |

Cross-cutting, non-domain code lives outside `modules/`:

- `core/`: settings, logging, error types, request context, time and ID utilities, security helpers
- `api/`: app-wide HTTP concerns (middleware, error handlers, response envelope,
  dependencies) and the versioned routers (`api/v1/`) that include module routers
- `db/`: engine and session factories, declarative base, naming conventions
- `workers/`: Celery application factory and beat schedule registration **(implemented, ADR-0020)**
- `plugins/`: the plugin API and host: manifests, compatibility, permissions,
  opt-in loading, guarded classifiers and a testing kit. Imports nothing from
  `modules/`; the `sources` registry and the `analysis` classification stage
  use it **(implemented, [ADR-0038](../decisions/0038-plugin-system.md), [plugins](../plugins/README.md))**

### 4.2 Module internal layout

Every module follows the same shape so a contributor can find things
without reading docs:

```
modules/<name>/
  __init__.py      # Public interface: re-exports the service facade and public schemas ONLY
  router.py        # FastAPI APIRouter: HTTP concerns only (parse, call service, map errors)
  schemas.py       # Pydantic v2 models: request/response DTOs and public data contracts
  models.py        # SQLAlchemy 2 ORM models (Mapped[...] typed); private to the module
  repository.py    # Data access: all SQL for this module lives here; private
  service.py       # Business logic; depends on repository and other modules' public interfaces
  tasks.py         # Celery tasks: thin wrappers that call the service
  connectors/      # (ingesting modules only) one file per external source adapter
```

Dependency direction inside a module:

```
router.py ─┐
tasks.py  ─┼──▶ service.py ──▶ repository.py ──▶ models.py ──▶ db/
           │        │
           │        └──▶ other modules' public interface (worldnexus.modules.<other>)
           └──▶ schemas.py
```

Rules:

1. A module may import another module **only** via `worldnexus.modules.<other>`
   (its `__init__.py`), never `worldnexus.modules.<other>.models` or
   `.repository`. This will be enforced in CI with an import-contract linter
   when the first two modules exist (Phase 2).
2. No foreign keys between tables owned by different modules **except** to the
   `events`, `geo` and `sources` modules, which are the shared spine of the
   platform (`sources` added by [ADR-0017](../decisions/0017-initial-domain-schema.md),
   because every record must be traceable to its source record).
   Other cross-module references are by ID and resolved through the owning
   module's service.
3. Routers contain no business logic and no SQL. Services contain no HTTP
   types (`Request`, `HTTPException`).
4. `core/` and `db/` never import from `modules/`.
5. Cyclic dependencies between modules are not allowed. If two modules need
   each other, the shared concept belongs in a third module or in `events`.

Rationale and alternatives: [ADR-0002](../decisions/0002-modular-monolith.md).

### 4.3 API design

- REST over HTTPS with JSON bodies, versioned under `/api/v1`.
- FastAPI's generated OpenAPI document is the contract. The TypeScript client
  in the web app is generated from it, never hand-written.
- Spatial responses use **GeoJSON** (RFC 7946) `FeatureCollection`s with
  coordinates in WGS 84 (`[longitude, latitude]`).
- All timestamps are ISO 8601 in UTC with an explicit `Z` offset.
- List endpoints are paginated (cursor-based) and filterable by bounding box,
  time range and category.
- Successful bodies use the envelope `{"data": ..., "meta": {"request_id": ...}}`
  **(implemented in `worldnexus/api/responses.py`)**.
- Errors use RFC 9457 Problem Details (`application/problem+json`) with `code`
  and `request_id` members **(implemented in `worldnexus/api/errors.py`)**.
- Every response carries `X-Request-ID` (accepted from the client if well
  formed, otherwise generated) **(implemented in `worldnexus/api/middleware.py`)**.
- CORS is off unless `CORS_ALLOW_ORIGINS` lists origins **(implemented)**.
- Routes get settings, database sessions and Redis through `Annotated`
  dependencies backed by resources created in the app lifespan
  **(implemented in `worldnexus/api/dependencies.py`)**.
- Health endpoints: `/api/v1/health` (process up) and `/api/v1/health/ready`
  (real `SELECT 1` and Redis `PING`; 503 with per-check status otherwise)
  **(implemented in `worldnexus/api/v1/health.py`)**.
- OpenAPI at `/api/v1/openapi.json`, Swagger UI at `/api/v1/docs`
  **(implemented)**.

Details: [ADR-0008](../decisions/0008-api-design.md),
[ADR-0016](../decisions/0016-api-foundation-conventions.md).

### 4.4 Data access

- SQLAlchemy 2.x with typed `Mapped[]` declarations.
- One driver, **psycopg 3**, with the async engine (`create_async_engine`) in
  both the API and Celery tasks, which run the async pipeline with
  `asyncio.run` ([ADR-0020](../decisions/0020-ingestion-pipeline.md) supersedes the
  planned sync engine for tasks). URL scheme `postgresql+psycopg://`.
- GeoAlchemy2 for PostGIS geometry columns. **(implemented)**
- Schema, ER diagram and table reference: [database.md](database.md)
  **(implemented: migration `0002`)**. UUID v7 keys, UTC `timestamptz`,
  CHECK-constrained enumerations, `updated_at` maintained by a trigger.
- Repositories (`modules/<name>/repository.py`) hold all SQL; they flush and
  never commit. **(implemented)**
- Alembic for every schema change; migrations are reviewed like code and are
  forward-only in production (down-migrations exist for local development).
- A single Alembic history for the whole monolith, with tables named
  `<module>_<entity>` so ownership is visible in the schema.

Details: [ADR-0004](../decisions/0004-backend-stack.md),
[ADR-0005](../decisions/0005-postgresql-postgis.md).

### 4.5 Background processing

- Celery with Redis as broker. Celery beat schedules each source's poll.
  **(Implemented: one `events.ingest_provider` task per enabled event provider
  every `poll_interval_seconds`, on the `ingest` queue; ADR-0020.)**
- Tasks are **idempotent**: re-running an ingestion for the same window never
  creates duplicates (upserts on `(source_id, external_id)`). **(Implemented,
  plus one event per origin record enforced by a unique index.)**
- Each poll takes a Redis lock per source so two workers never fetch the same
  source at once. **(Implemented.)**
- Retries use exponential backoff with jitter and respect `Retry-After`.
  **(Implemented in the provider HTTP client, together with per-provider
  request budgets shared through Redis; ADR-0019.)**
- Long-running AI jobs go to a separate queue so they cannot starve ingestion.
  **(Implemented: `analysis` queue and `analysis-worker` service, ADR-0024.)**

Details: [ADR-0006](../decisions/0006-redis-celery.md).

---

## 5. Data architecture

### 5.1 Ingestion pipeline

```
 fetch ──▶ store raw ──▶ parse & validate ──▶ normalize ──▶ enrich ──▶ upsert ──▶ index/cache
 (connector)  (payload    (Pydantic schema    (to canonical  (geocode,  (domain     (invalidate
              + metadata)  per source)         model)         classify)  tables)     API cache)
```

- **Connectors** are small adapters, one per source. **(Implemented as
  `BaseProvider`: `fetch(window) -> list[RawRecord]` and
  `normalize(record) -> OutT`, discovered through the `worldnexus.providers`
  entry-point group; ADR-0019, [providers.md](../providers.md).)**
- **Raw payloads are retained** (with a retention policy per source) so that
  normalization can be replayed after a bug fix, and so every record can be
  audited against what the source actually published.
- **Validation failures are quarantined**, logged with the source and reason,
  and never silently dropped or "fixed up" with guessed values.
- **(Implemented as `ingest_provider` in `modules/events/ingestion.py`,
  [ADR-0020](../decisions/0020-ingestion-pipeline.md).)** Fetch, validate and
  normalize per provider; store raw records (unchanged ones skipped, rejected
  ones quarantined); create, update or retract the record's event; record run
  statistics in `sources_ingestion_run`. Run by Celery beat or by hand with
  `python -m worldnexus.ingest`.
- **Enrichment and deduplication (implemented,
  [ADR-0021](../decisions/0021-enrichment-and-deduplication.md),
  [enrichment.md](enrichment.md)).** Every created or updated event is enriched
  (ISO country codes, place country, coordinate checks, category, entities,
  fingerprint, provider identifiers), compared with candidate reports by a
  deterministic rule engine, and grouped into clusters with its duplicates.
  Decisions, rationale and each processing step are stored; source records
  and events are never merged. No geocoding against boundaries yet (Phase 3).
- **Intelligence processing (implemented,
  [ADR-0024](../decisions/0024-intelligence-processing-pipeline.md),
  [intelligence-pipeline.md](intelligence-pipeline.md)).** Every new or changed
  source record version becomes one job on the `analysis` queue that runs nine
  versioned stages (extraction, normalization, interpretation, classification, entities,
  deduplication, relationships, evidence passages, summaries), stores each
  stage run, retries failures with backoff and never writes to source or
  event tables. Language models are optional and off by default.

### 5.2 Canonical event model

**Implemented and superseded** by [canonical-events.md](canonical-events.md)
(the format, ADR-0018) and [database.md](database.md) (the tables, ADR-0017). The
differences from the sketch below: provenance moved to `events_event_source`
(an event can cite several source records, exactly one as `origin`), and the
point lives in `events_event_location` as `geography(Point, 4326)`. The
original sketch is kept for history:

| Field | Type | Notes |
|---|---|---|
| `id` | UUID v7 | Time-ordered, generated server-side |
| `category` | enum | e.g. `earthquake`, `storm`, `conflict`, `cyber_incident` |
| `title` | text | From source; never AI-generated in this field |
| `occurred_at` | timestamptz | When it happened (source-reported) |
| `occurred_until` | timestamptz, nullable | For events with duration |
| `geometry` | `geometry(Geometry, 4326)` | Point, line or polygon; nullable if not locatable |
| `location_precision` | enum | `exact`, `city`, `region`, `country`, `unknown` |
| `severity` | numeric, nullable | Source-native scale stored alongside a normalized 0–1 value |
| `source_id` | FK → `sources_source` | Mandatory |
| `external_id` | text | Source's own identifier; unique with `source_id` |
| `source_url` | text | Link to the original record |
| `fetched_at` | timestamptz | When WorldNexus retrieved it |
| `attributes` | JSONB | Category-specific data, validated by a per-category schema |

### 5.3 Provenance and integrity rules

These are non-negotiable and apply to every module:

1. Every stored record has `source_id`, `source_url` (when the source offers
   one) and `fetched_at`.
2. **No invented live data.** Demo, seed and test data is clearly labelled
   (`source = "fixture"`), lives only under test or fixture directories, and
   is never loaded by a production code path.
3. AI-generated content is stored separately from source data, labelled as
   AI-generated in the API and UI, records the model and prompt version used,
   and cites the source records it was derived from.
4. Each source's license and terms of use are recorded in the source registry
   and in [docs/data-sources](../data-sources/README.md) **before** the
   connector is merged.

Details: [ADR-0010](../decisions/0010-data-provenance.md).

### 5.4 Storage

| Store | Holds | Notes |
|---|---|---|
| PostgreSQL + PostGIS | All domain data, raw payload metadata, source registry, job audit | GiST indexes on geometry, BRIN/B-tree on time columns |
| Redis | Celery broker/results, HTTP response cache, locks, rate-limit counters | Treated as disposable; losing it loses no domain data |
| Object storage (later) | Large raw payloads if Postgres becomes unsuitable | Deferred until measured need |

Time-series volume (weather, markets) will be evaluated in Phases 4–5. Native
Postgres partitioning is the first option; a time-series extension is
considered only if measurements show the need.

---

## 6. Frontend architecture

### 6.1 Stack

React with TypeScript (strict mode), built with Vite. Tailwind CSS for
styling, shadcn/ui for accessible primitives (copied into the repo, so they
are our code and carry no runtime dependency on a component library).
globe.gl (built on Three.js) renders the 3D globe. TanStack Query manages
server state (fetching, caching, refetch intervals). Details:
[ADR-0007](../decisions/0007-frontend-stack.md).

**(implemented: Tailwind CSS 4, shadcn/ui configuration and the design
system, [ADR-0022](../decisions/0022-frontend-design-system.md),
[design-system.md](../frontend/design-system.md))**. Tokens live in
`src/styles/`, primitives in `src/components/ui/`. **(implemented: React
Router, TanStack Query, the generated OpenAPI client and the application
shell, [ADR-0023](../decisions/0023-routing-server-state-and-app-shell.md))**.

### 6.2 Layout

```
apps/web/src/
  app/              # Providers (QueryClient, preferences), route table, navigation, lazy pages
  components/
    ui/             # shadcn/ui primitives (generated, then owned by us)
    *.tsx           # Shared composite components used by 2+ features
  features/
    <feature>/      # One folder per user-facing feature (globe, events, timeline, ...)
      components/   # Feature-specific components
      hooks/        # Feature-specific hooks (data fetching via the generated client)
      types.ts      # Feature-local types (API types come from the generated client)
      index.ts      # Public exports of the feature
  lib/
    api/            # Generated OpenAPI client + thin fetch wrapper
    utils.ts        # Small pure helpers (e.g. shadcn's cn())
  styles/           # Tailwind entry CSS, design tokens
```

Rules: features do not import from other features' internals (only their
`index.ts`); `components/ui` has no knowledge of the domain; data fetching
goes through hooks that wrap the generated client.

### 6.3 Globe rendering

- The globe component is isolated in `features/globe` and receives plain,
  typed data (points, arcs, polygons); it does not fetch data itself.
  **(implemented: `GlobeView`, fed by the Global Overview; ADR-0029)**
- Large datasets are requested by viewport (bounding box) and filters, capped
  with an explicit `truncated` flag, and clustered by zoom in the browser.
  Server-side aggregation is deferred until a source exceeds the cap
  (ADR-0029). **(implemented: `GET /api/v1/events/points`, `features/globe/clustering.ts`)**
- The globe is lazy-loaded so the rest of the UI is usable before WebGL starts. **(implemented)**
- An accessible, non-WebGL list/table view of the same data is always available. **(implemented: the overview's List view)**
- Performance decisions: [docs/frontend/globe.md](../frontend/globe.md).

### 6.4 Mobile companion

**(implemented: ADR-0040, [mobile.md](../frontend/mobile.md))** Phones get a
separate layout at `/m` (`features/mobile`): its own shell with a bottom tab
bar and pages for the feed, event details, a simplified SVG globe (`d3-geo`,
no WebGL), countries, saved watchlists, alerts and search. It reuses the API
hooks, the event detail view and the design tokens, not the desktop layouts.
Watchlists and alert state stay in the browser; an optional service worker,
registered for `/m/` only, displays watchlist notifications and does nothing
else.

---

## 7. Cross-cutting concerns

### 7.1 Configuration and secrets

- All configuration comes from environment variables, loaded and validated by
  a typed `Settings` class (pydantic-settings). The app refuses to start on
  missing or invalid required settings. **(implemented in `core/settings.py`;
  a unit test keeps it in sync with `.env.example`)**
- `.env.example` documents every variable with safe placeholder values.
  `.env` is git-ignored. No credential is ever committed, logged or sent to the browser.
- The web app only receives variables prefixed `VITE_`, and none of them may be secret.

Details: [ADR-0011](../decisions/0011-configuration-and-secrets.md).

### 7.2 Security

- Feed content is untrusted input: validated with Pydantic, length-limited,
  and HTML is sanitized before display. The frontend never uses
  `dangerouslySetInnerHTML` on source content.
- **(Implemented for providers, ADR-0019.)** Outbound fetches use explicit timeouts, size limits and an allowlist of
  source hosts held in the source registry (mitigates SSRF).
- Dependencies are pinned through lockfiles (`uv.lock`, `pnpm-lock.yaml`) and
  scanned with `make audit` (Bandit, pip-audit, pnpm audit, Gitleaks). There is
  no CI yet, so scans run by hand.
- **(Implemented, security audit 2026-12.)** Request bodies are capped
  (`MAX_REQUEST_BODY_BYTES`, 413 beyond it), API responses send `nosniff` and
  `no-referrer`, and invalid API keys count against the anonymous rate limit.
  Findings, open items and accepted risks:
  [audit-2026-12.md](../security/audit-2026-12.md).
- Security reporting process: [SECURITY.md](../../SECURITY.md).

### 7.3 Observability

- Structured JSON logs with request IDs and task IDs. **(Request IDs and JSON
  logs implemented in `core/logging.py` and `api/middleware.py`; task IDs arrive
  with Celery.)**
- Per-source ingestion metrics: last success, records fetched, failures, latency.
- **(Implemented, ADR-0037.)** Prometheus metrics at `GET /metrics` (internal,
  token-protected in production): request rate and latency per route,
  unhandled errors, provider status and last success, ingestion runs by
  outcome, analysis jobs by status, the connection pool and worker heartbeat
  age per queue. Worker health also at `GET /api/v1/admin/workers`. Reference:
  [observability.md](../deployment/observability.md).
- OpenTelemetry tracing remains optional for later; the logging format and
  middleware make adding it an addition, not a rewrite.

### 7.4 Time and location conventions

- Store and transmit UTC; convert to local time only in the UI.
- Coordinates are WGS 84 (SRID 4326). GeoJSON order is `[lon, lat]`.
  Code that accepts `lat, lon` arguments must name them explicitly.

---

## 8. Testing strategy

| Layer | Tool | Scope | Runs against |
|---|---|---|---|
| Backend unit | Pytest | Services, parsers, normalizers (pure logic) | No I/O |
| Backend integration | Pytest | Repositories, migrations, API routes | Real PostGIS + Redis from Docker Compose |
| Connector contract | Pytest | Each connector parses recorded real responses | Recorded fixtures, labelled with capture date and source |
| Frontend unit/component | Vitest + Testing Library | Hooks, components | jsdom |
| End-to-end | Playwright | Nine critical user journeys (implemented, `make e2e`) | Full stack via Docker Compose, on a separate database seeded from recorded GDELT data |

Rules: no test reaches a live third-party source in CI; database tests use a
real PostGIS (spatial behavior cannot be mocked faithfully); a test is only
reported as passing after it has actually been executed.
Resilience tests cover provider, Redis and database outages (a database or
Redis outage is a `503` with `Retry-After`), invalid responses, duplicates,
missing locations, LLM timeouts and empty feeds; `make coverage` reports
coverage. Details: [ADR-0009](../decisions/0009-testing-strategy.md),
[testing.md](../testing.md).

---

## 9. Repository layout

```
worldnexus/
├── apps/
│   ├── api/                 # Python backend (FastAPI + Celery), package `worldnexus`
│   │   ├── src/worldnexus/
│   │   │   ├── core/        # settings, logging, errors, shared utilities
│   │   │   ├── db/          # engine, sessions, Base, naming conventions
│   │   │   ├── modules/     # bounded-context modules (created per roadmap phase)
│   │   │   └── workers/     # Celery app and beat schedule
│   │   ├── alembic/         # migrations (single history)
│   │   └── tests/{unit,integration}/
│   ├── mcp/                 # read-only MCP server over the public API (ADR-0035)
│   ├── desktop/             # Electron desktop client around the web build (ADR-0042)
│   └── web/                 # React + TypeScript + Vite frontend
│       ├── src/{app,components/ui,features,lib,styles}/
│       ├── public/
│       └── tests/
├── sdks/                    # client libraries over the public API (ADR-0036)
│   ├── openapi.json         # API snapshot the SDKs are typed and tested against
│   ├── python/              # `worldnexus-sdk` + the `worldnexus` CLI
│   └── typescript/          # `worldnexus-sdk` (npm)
├── e2e/                     # Playwright end-to-end tests (whole-system)
├── docs/
│   ├── architecture/        # this document and diagrams
│   ├── decisions/           # architecture decision records (ADRs)
│   ├── data-sources/        # per-source license, terms and provenance notes
│   └── roadmap.md
├── infra/
│   ├── docker/              # Dockerfiles (api, web dev images)
│   └── postgres/            # database init scripts
├── scripts/                 # developer scripts (bootstrap, codegen)
├── .github/                 # issue and PR templates, CI and audit workflows
├── docker-compose.yml       # local stack: db, redis, api, web
├── Makefile                 # dev, test, lint, format, migrate, down
├── .env.example             # every config variable, safe placeholders
├── CLAUDE.md                # engineering instructions for AI assistants and humans
└── README.md, CONTRIBUTING.md, SECURITY.md, CODE_OF_CONDUCT.md, LICENSE, NOTICE
```

Rationale: [ADR-0003](../decisions/0003-monorepo-layout.md).

---

## 10. Decision index

See [docs/decisions/README.md](../decisions/README.md) for the full list of
architecture decision records and their status.

## 11. Open questions

| # | Question | Decide by |
|---|---|---|
| 1 | Which first event source? (Candidate: USGS earthquake GeoJSON feeds, public domain. Terms to be confirmed when the connector is written.) | Phase 2 start |
| 2 | Server-side clustering approach for the globe (PostGIS `ST_ClusterDBSCAN` vs. H3 hex-binning) | Phase 2, after measuring |
| 3 | Which news sources have licenses compatible with storing and displaying excerpts | Phase 3 start |
| 4 | Market data source: free sources are limited and often restrict redistribution | Phase 5 start |
| 5 | AI model provider(s) and whether a local-model option is required | Phase 7 start |
| 6 | Production hosting target | Decided: single-host Compose or any container platform with the same images (ADR-0037) |
