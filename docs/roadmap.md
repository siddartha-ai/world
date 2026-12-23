# WorldNexus Development Roadmap

| | |
|---|---|
| Last updated | 2026-12-22 |
| Current phase | **Phase 2 in progress**, Phase 1 done. Much of phases 2, 7 and 8 was pulled forward at the project owner's request; the lists below mark what is done |

Each phase delivers a usable, tested increment and ends only when its exit
criteria are met **and verified by actually running the checks**. Modules are
created when their phase begins, never earlier. Dates are intentionally
omitted until the team's capacity is known; phases are ordered by dependency.

Data sources named below are **candidates**. Each must pass the data-source
review in [docs/data-sources](data-sources/README.md) (license, terms,
attribution, rate limits) before a connector is written.

---

## Phase 0: Engineering foundation ✅

- Architecture document, 14 ADRs, roadmap
- Monorepo directory structure
- CLAUDE.md, README, CONTRIBUTING, SECURITY, Code of Conduct, Apache-2.0 LICENSE + NOTICE
- `docker-compose.yml` with PostGIS and Redis; `.env.example`; `.editorconfig`; `.gitignore`
- Issue and pull request templates

**Exit criteria:** documents reviewed; `docker compose config` validates; initial commit made.

---

## Phase 1: Walking skeleton ✅

Items marked ✅ are done and were verified by running them.

Goal: a thin, end-to-end slice through every layer, with CI, but no domain features.

Backend (`apps/api`)
- ✅ `pyproject.toml` with uv, Ruff, mypy strict, Pytest
- ✅ `core/settings.py` (pydantic-settings)
- ✅ Structured JSON logging, request ID middleware, centralized error handling (Problem Details), CORS from settings ([ADR-0016](decisions/0016-api-foundation-conventions.md))
- ✅ `db/` async engine (psycopg 3), declarative base with naming conventions
- ✅ Async session factory and dependency injection for the API (settings, DB session, Redis)
- ✅ ~~Sync session factory for Celery~~ Celery tasks run the async pipeline with `asyncio.run` and the async engine instead ([ADR-0020](decisions/0020-ingestion-pipeline.md))
- ✅ Alembic initialized; first migration ensures the `postgis` extension
- ✅ `create_app()` factory; `/api/v1/health` and `/api/v1/health/ready` (checks Postgres and Redis); OpenAPI at `/api/v1/openapi.json`
- ✅ Celery app factory with one no-op health task (`workers.ping`); beat configured from enabled providers ([ADR-0020](decisions/0020-ingestion-pipeline.md))
- ✅ First ingestion pipeline pulled forward at the project owner's request: GDELT events, USGS earthquakes and Open-Meteo forecasts; raw records, event create/update/retract, de-duplication, run statistics, Celery tasks and `python -m worldnexus.ingest` ([ADR-0020](decisions/0020-ingestion-pipeline.md), [data sources](data-sources/README.md))
- ✅ Event enrichment and deterministic deduplication pulled forward at the project owner's request: ISO 3166 country normalization (`geo_country` loaded from Debian iso-codes), place-name country resolution, coordinate checks, category identification, entity extraction, fingerprints, rule-based duplicate detection with stored decisions and rationale, report clusters, last-seen timestamps and processing history ([ADR-0021](decisions/0021-enrichment-and-deduplication.md), [enrichment.md](architecture/enrichment.md))
- ✅ Intelligence processing pipeline pulled forward at the project owner's request: per-record-version jobs over source records with eight versioned stages (extraction, normalization, classification, entities, deduplication, relationships, evidence passages, summaries), stored stage runs, retry with backoff, dead jobs, an `analysis` queue and worker, optional provider-independent language models (off by default) and a token-protected admin API ([ADR-0024](decisions/0024-intelligence-processing-pipeline.md), [intelligence-pipeline.md](architecture/intelligence-pipeline.md))
- ✅ AI-assisted classification and entity extraction pulled forward at the project owner's request: one extractor for category, entities, event time and key statements with modality; optional model output verified against the text (nothing invented, speculation never upgraded); rule fallback; a 32-case synthetic evaluation set with measured precision, recall and accuracy ([ADR-0025](decisions/0025-ai-assisted-extraction.md), [extraction-evaluation.md](architecture/extraction-evaluation.md))
- ✅ AI Intelligence Analyst pulled forward at the project owner's request: questions answered only from stored evidence passages (full-text retrieval, time and country filters), optional model with validated citations, a no-model search mode, stored relationship findings, stated limitations, an audit table, per-IP rate limits and the `/ai-intelligence` page ([ADR-0026](decisions/0026-grounded-ai-analyst.md), [ai-analyst.md](architecture/ai-analyst.md))
- ✅ Evidence and source verification engine pulled forward at the project owner's request: source types, source-reported claims with supporting, contradicting and context evidence, independent-origin detection (same publisher, syndicated text, wire reports, press releases), evidence labels and quality, claim confidence and provenance history, an evidence API and panel ([ADR-0027](decisions/0027-evidence-and-source-verification.md), [evidence-verification.md](architecture/evidence-verification.md))
- ✅ Event correlation and knowledge graph pulled forward at the project owner's request: deterministic cross-category rules (natural hazard → infrastructure, supply disruption → commodity, cyber threat → software ecosystem, trade restriction → industry) using time, place, category, extracted entities and quoted attributions; labels from directly documented to hypothesis, confidence, explanations, expiry and re-evaluation; a graph API and an SVG graph and list view; a 25-case synthetic evaluation set with false-positive traps; PostgreSQL only, no graph database ([ADR-0028](decisions/0028-event-correlation-and-knowledge-graph.md), [event-correlation.md](architecture/event-correlation.md))
- ✅ Country intelligence profiles pulled forward at the project owner's request: a profile per ISO country built from stored events (overview, recent events, disasters, weather, finance, cyber, technology, energy, daily timeline, co-occurring countries and organizations), source attribution and last-updated times, "unavailable" for anything without a connected source, no scores; an activity-map selector, profile page and comparison of up to four countries ([ADR-0030](decisions/0030-country-intelligence-profiles.md), [country-profiles.md](architecture/country-profiles.md))
- ✅ Global Impact Graph pulled forward at the project owner's request: a graph query service over stored placements, extracted mentions, links and correlations; event, organization/place, country and industry nodes; every edge labelled direct, inferred or hypothetical with confidence, quote and sources; progressive loading (bounded event neighbourhoods, paged hubs); a React Flow page with expand/collapse, filters, search, an evidence panel and a list view ([ADR-0031](decisions/0031-global-impact-graph.md), [impact-graph.md](architecture/impact-graph.md))
- ✅ Scenario Lab pulled forward at the project owner's request: a `scenarios` module with five deterministic, versioned models (crude oil price shock, shipping route disruption, electricity price increase, natural disaster in an industrial region, trade restriction), parameter ranges, best/base/worst cases, one-at-a-time sensitivity, saved runs with model snapshots, input hashes and a reproducibility check, every result labelled hypothetical; a page with live results, SVG charts, recorded observations kept apart and Markdown/CSV/JSON export ([ADR-0032](decisions/0032-scenario-lab.md), [scenario-lab.md](architecture/scenario-lab.md))
- ✅ Historical Event Replay pulled forward at the project owner's request: a timeline API (density per bucket with `date_bin`, per-category counts, source coverage from ingestion polling windows), a streamed CSV export with formula escaping, publication time on event summaries; a `/replay` page with play/pause, speed, date range, category and country filters, a density chart that marks polling gaps, globe markers in sync with the step, occurred vs published times, relationships via the Impact Graph and a two-period comparison ([ADR-0033](decisions/0033-historical-replay.md), [historical-replay.md](architecture/historical-replay.md))
- ✅ Public REST API pulled forward at the project owner's request: earthquake, weather and news feeds, event sources, country lookup, a server-sent event stream with resume, rate limits with `RateLimit-*` headers on every route but health, optional hashed API keys (`make apikey`), daily usage counters with an admin report, route-aware access logs without IP addresses, a versioning policy and a usage guide ([ADR-0034](decisions/0034-public-rest-api.md), [public-api.md](api/public-api.md))
- ✅ MCP server pulled forward at the project owner's request: `apps/mcp` (`worldnexus-mcp`), a read-only stdio server on the official MCP SDK with eight tools (event search and details, country intelligence, earthquakes, weather, related events, source evidence, global statistics) that call the public API with `GET` only; typed, bounded arguments, structured results with source attribution, untrusted-content notices, timeouts, size limits and retries, protocol tests in process and over stdio, client configuration examples ([ADR-0035](decisions/0035-mcp-server.md), [mcp.md](api/mcp.md))
- ✅ CLI and SDKs pulled forward at the project owner's request: `sdks/python` (`worldnexus-sdk`, typed Pydantic models checked against the OpenAPI document, plus the `worldnexus` CLI with `status`, `events search/get`, `countries list`, `earthquakes`, `sources` and `config`) and `sdks/typescript` (`worldnexus-sdk`, types generated from the OpenAPI document, no runtime dependencies); authentication, pagination with iterators, retries with backoff and `Retry-After`, one error hierarchy, unit tests, examples, semantic versioning, packages ready but not published, and a developer quick start ([ADR-0036](decisions/0036-cli-and-sdks.md), [sdks.md](api/sdks.md))
- ✅ Security audit at the project owner's request: Bandit, Semgrep, pip-audit, pnpm audit, Gitleaks and Trivy plus a manual review of 18 areas; fixed a regex denial of service on feed text, a rate-limit bypass with made-up API keys, unlimited request bodies, missing `nosniff`/`no-referrer` headers and one unchecked link, each with a regression test; `make audit`; open production items recorded ([audit-2026-12.md](security/audit-2026-12.md), SECURITY.md)
- ✅ Performance, observability and deployment pulled forward at the project owner's request: a 200,000-event synthetic benchmark with query plans, trigram search indexes (migration 0013), faster globe point and provenance queries, separate framework chunks in the web build; Prometheus metrics (API latency, errors, providers, ingestion, analysis jobs, connection pool, worker heartbeats), `GET /api/v1/admin/workers`, production settings checks and `python -m worldnexus.configcheck`; production images (non-root, health checks), `docker-compose.prod.yml` with Caddy (automatic HTTPS), separate migrator and app database roles, Redis password, trusted proxy; backup, restore and rollback procedures; VPS and managed-hosting guides, tested from a clean checkout ([ADR-0037](decisions/0037-production-deployment-and-observability.md), [docs/deployment](deployment/README.md))
- ✅ Contributor documentation at the project owner's request: a documentation index with an architecture diagram, configuration and troubleshooting guides, a community guide (where to ask, Discussions categories, labels, good first issues), issue forms for bugs, features, data sources and docs, label definitions, and a changelog ([docs/README.md](README.md), [community](community/README.md), [CHANGELOG.md](../CHANGELOG.md))
- ✅ Plugin system pulled forward at the project owner's request: `worldnexus.plugins` entry points with manifests, plugin API version 1.0 compatibility, declared permissions (network, ingest_events, classify_text, define_layers), opt-in loading with `PLUGINS_ENABLED`, `PLUGIN_<ID>_*` settings, error isolation and guarded classifiers, plugin providers in the registry, plugin suggestions in the classification stage (k3), declarative map layers on the Global Overview, `GET /api/v1/plugins`, a testing kit, the `plugins/multilingual-hazards` example and a contributor guide ([ADR-0038](decisions/0038-plugin-system.md), [plugins](plugins/README.md))
- ✅ Mobile companion pulled forward at the project owner's request: a separate phone layout at `/m` with a bottom tab bar; an event feed (20 at a time, time range, category, severity and region filters), event details, a simplified SVG globe drawn with `d3-geo` (Natural Earth land, grid clusters, drag and button rotation, no WebGL, the same clusters as a list), condensed country intelligence, saved watchlists shared with the desktop overview, alerts for new events per watchlist with optional device notifications through a display-only service worker, and search for events and countries; reduced work on Save-Data and low-core devices; a phone journey in the e2e suite ([ADR-0040](decisions/0040-mobile-companion.md), [mobile.md](frontend/mobile.md))
- ✅ Desktop application pulled forward at the project owner's request: an Electron client (`apps/desktop`) that serves the web app from its bundle on a privileged `worldnexus://` protocol, forwards `/api` to a configured server and adds the API key in the main process, stores the key with the OS credential store (session-only without one), keeps validated local settings, shows native notifications for watchlist alerts, announces new releases once a day, hardens the renderer (sandbox, context isolation, narrow bridge, navigation and permission guards, Electron fuses), packaging for macOS, Windows and Linux with a packaged-build smoke test, and a desktop journey ([ADR-0042](decisions/0042-desktop-application.md), [desktop](desktop/README.md))
- ✅ Risk indicators pulled forward at the project owner's request: a `risk` module with descriptive indicators per country and category (activity against a 90% usual range from the previous eight windows, Poisson or negative binomial, only from windows with enough source coverage; severity mix with Wilson intervals; concentration), no combined score, dependencies reported unavailable, `GET /api/v1/risk/countries/{code}` and `/risk/overview`, cards on the country profile, mobile country page and countries page, and an evaluation on the recorded USGS M5.5+ catalogue 2016–2025 with `make risk` ([ADR-0041](decisions/0041-risk-indicators.md), [risk-intelligence.md](architecture/risk-intelligence.md))
- ✅ Live layers pulled forward at the project owner's request: the aurora forecast (NOAA), the space station and its path (NASA) and the weather in 42 cities (Open-Meteo) on the globe, each with a switch; a `live` module with snapshots in Redis and `GET /api/v1/live/{aurora,station,weather}` ([ADR-0043](decisions/0043-live-layers.md))
- ✅ Multilingual intelligence pulled forward at the project owner's request: GDELT Translingual (optional) with each event's source language, language identification from script and function words (normalization `n2`), country names in Spanish, French, German, Portuguese, Italian and Indonesian with spans into the original, an optional model translation stage (`z1`) storing labelled, checked translations apart from the original (migration 0014), original language and translations in the evidence API and panel, and a 46-case synthetic evaluation set with `make analyze ARGS=evaluate-multilingual` ([ADR-0039](decisions/0039-multilingual-intelligence.md), [multilingual.md](architecture/multilingual.md))
- ✅ Test asserting `.env.example` matches `Settings` fields
- ✅ Initial domain schema pulled forward at the project owner's request: 15 tables for `identity`, `geo`, `sources`, `events`, `analysis` with repositories and tests; no routes, services or data ([ADR-0017](decisions/0017-initial-domain-schema.md), [database.md](architecture/database.md))
- ✅ Canonical event format pulled forward at the project owner's request: Pydantic schema, validation rules, seeded taxonomy, evidence table, storage service and specification ([ADR-0018](decisions/0018-canonical-event-format.md), [canonical-events.md](architecture/canonical-events.md))
- ✅ External data provider framework pulled forward at the project owner's request: `BaseProvider`, entry-point registry, async HTTP client (auth, timeouts, retries with backoff, Redis-shared request budgets, response validation, size limits, host allowlist), passive health, env configuration and `GET /api/v1/providers`; no real provider yet ([ADR-0019](decisions/0019-provider-framework.md), [providers.md](providers.md))

Frontend (`apps/web`)
- ✅ Vite + React + TypeScript strict; ESLint + Prettier
- ✅ Tailwind; shadcn/ui initialized
- ✅ Design system pulled forward at the project owner's request: dark-first tokens and light theme, type scale, status, severity and chart color systems, buttons, badges, cards, tooltips, data table, dialog, drawer, loading/skeleton/empty/error states, keyboard and focus support, contrast tests ([ADR-0022](decisions/0022-frontend-design-system.md), [design-system.md](frontend/design-system.md))
- ✅ App shell pulled forward at the project owner's request: sidebar, top bar, global search, country and time-range selectors (URL state), system notifications, theme and motion preferences, route error boundary, responsive navigation, thirteen routed and lazy-loaded sections with honest coming-soon pages ([ADR-0023](decisions/0023-routing-server-state-and-app-shell.md))
- ✅ OpenAPI client generation (`make api-client`, openapi-typescript + openapi-fetch); health and provider status shown in the UI from the real API (Developer Platform page)
- ✅ Vitest + Testing Library configured with one component test

Platform
- ✅ Dev Dockerfiles for api and web in `infra/docker/`; compose services `api`, `web` with health checks ([ADR-0015](decisions/0015-local-dev-environment.md))
- ✅ `Makefile`: `dev`, `test`, `lint`, `format`, `migrate`, `down`; install guide in `docs/development.md`
- ✅ Compose services `worker`, `beat`
- ✅ GitHub Actions: lint, type check, unit + integration tests (with PostGIS/Redis services), build (`.github/workflows/ci.yml` runs `make lint` and `make test` in docker compose; `make e2e` runs the browser journeys there too)
- ✅ Secret scanning and dependency audit in CI (`.github/workflows/audit.yml` runs `make audit` on pull requests, on `main` and weekly)
- ✅ Playwright configured, pulled forward and extended at the project owner's request: nine critical user journeys (dashboard, real data, globe marker, event details, country filter, search, source evidence, intelligence summary, country intelligence) on a separate database seeded from the recorded GDELT export through the real pipeline (`make e2e`); resilience tests for provider, Redis and database outages, invalid responses, duplicates, missing locations, LLM timeouts and empty feeds (a database or Redis outage is now a 503 with `Retry-After`); coverage reports (`make coverage`) ([testing.md](testing.md))
- ✅ Routing library decision: React Router ([ADR-0023](decisions/0023-routing-server-state-and-app-shell.md))

**Exit criteria:** `docker compose up` brings up the full stack; CI is green on
`main`; Playwright smoke test passes in CI; README commands are real.

---

## Phase 2: Events core and the globe

Goal: real global events, from one public source, on a 3D globe.

- `sources` module: source registry (license, terms, schedule, host allowlist, health). *Tables and repositories exist (ADR-0017). The provider framework, with per-provider health and the status endpoint, exists (ADR-0019); syncing provider metadata into `sources_source`, Celery tasks, raw record storage and ingestion runs exist too (ADR-0020).*
- `events` module: canonical event model, spatial and time indexes, upsert by `(source_id, external_id)`. *Tables, indexes, record upsert and spatial repository queries exist (ADR-0017). The canonical event format (Pydantic schema, validation rules, ten-category taxonomy, evidence and confidence) and its storage service exist ([ADR-0018](decisions/0018-canonical-event-format.md), [spec](architecture/canonical-events.md)); updating and retracting events from changed records and de-duplication exist (ADR-0020); routes remain.*
- ✅ First connectors: USGS earthquake GeoJSON feeds, GDELT 2.0 events and Open-Meteo forecasts, reviewed in [data-sources](data-sources/README.md) (ADR-0020). Real recorded fixtures for USGS and Open-Meteo still to capture (`make record-fixtures`)
- Raw payload retention policy (quarantine for invalid records exists, ADR-0020)
- ✅ API: list events by bbox/time/category/severity/country/source with search and cursor pagination, GeoJSON points for the globe, event detail with source records and attribution ([ADR-0029](decisions/0029-globe-rendering-and-events-read-api.md))
- Frontend: ✅ `features/globe` with globe.gl (lazy-loaded, clustering by zoom, [performance notes](frontend/globe.md)), ✅ event detail drawer, time/category/region/severity filters, accessible list view, ✅ Global Overview dashboard (headline counts, timeline filter, live feeds, local watchlists; [dashboard notes](frontend/dashboard.md)), ✅ Live Intelligence event explorer and event pages ([explorer notes](frontend/explorer.md))
- Import-contract check for module boundaries enabled in CI
- Coverage floor set for service and parser code

**Exit criteria:** events from the live source appear on the globe within one
polling interval, each linked to its original record; contract tests use
recorded real responses; e2e test covers "open globe → select event → see source".

---

## Phase 3: News and geospatial context

- `geo` module: places, administrative boundaries, gazetteer, reverse geocoding. *`geo_country` table exists (ADR-0017), loaded with ISO 3166-1 and used for country normalization (ADR-0021).*
- `news` module: articles, publishers, article ↔ event linking. *Headlines by topic from GDELT's Global Knowledge Graph exist, pulled forward at the project owner's request ([ADR-0044](decisions/0044-news-headlines-and-domain-pages.md)); linking them to events remains.*
- ✅ The seven domain pages (Geopolitics, Finance, Cyber, Climate & Disasters, Maritime & Trade, Infrastructure, Technology) in a first version: headlines, event feeds and source status ([domains.md](frontend/domains.md)). Their dedicated data arrives with the phases below
- Candidate sources to evaluate: GDELT DOC article API (the GDELT Event Database already feeds events, ADR-0020), publisher RSS feeds with permissive terms, Natural Earth (boundaries), GeoNames (gazetteer)
- Globe layers: country boundaries, choropleth by event density
- Server-side clustering approach decided by measurement (ADR)

**Exit criteria:** an event shows related news with publisher attribution;
boundary layers render; licensing reviewed for every source.

---

## Phase 4: Weather

- `weather` module: observations, forecasts, official alerts as events
- ✅ Official alerts as events: extreme US weather ([nws-alerts](data-sources/nws-alerts.md)) and disasters worldwide ([gdacs-alerts](data-sources/gdacs-alerts.md)), ADR-0044
- Candidate sources: Open-Meteo (its daily forecast already feeds hazard events, ADR-0020), national meteorological services (terms to be reviewed)
- Time-series storage strategy measured and decided (ADR)
- Globe: alert polygons; panel: forecast for a selected place

**Exit criteria:** weather alerts appear as events with source links; query
performance measured and documented.

---

## Phase 5: Financial information

- `markets` module: instruments, indicators, time series
- Candidate sources: central bank and statistics-agency open data (e.g. FRED, ECB, World Bank); market price sources only where terms allow redistribution
- Clear labelling of data delay and timestamp on every value

**Exit criteria:** indicators displayed with source, timestamp and delay;
no source used in breach of its terms.

---

## Phase 6: Cybersecurity intelligence

- `cyber` module: vulnerabilities (CVE), advisories, known-exploited flags
- ✅ CISA Known Exploited Vulnerabilities catalog as events ([cisa-kev](data-sources/cisa-kev.md), ADR-0044)
- ✅ New critical vulnerabilities from the National Vulnerability Database as events ([nvd-cves](data-sources/nvd-cves.md)); a searchable CVE store remains
- Candidate sources: vendor advisories
- Cyber incidents with geographic attribution shown on the globe only when the source provides a location (never inferred without labelling precision)

**Exit criteria:** vulnerabilities and advisories searchable with source links;
location precision visible in UI.

---

## Phase 7: AI-powered event analysis

- Finalize [ADR-0014](decisions/0014-ai-analysis-boundary.md): provider(s), local-model option, cost limits. *The provider-neutral interface (Anthropic and OpenAI-compatible, both optional) exists (ADR-0024).*
- `analysis` module: event summaries (*rule-based summaries with claims and an optional model path exist, ADR-0024*), related-event clustering (deterministic duplicate grouping already exists, ADR-0021), cross-domain correlation, Q&A over stored records (*a grounded analyst with validated citations exists, ADR-0026*). *Summary, claim and evidence tables exist (ADR-0017).*
- Every AI output labelled, versioned (model + prompt), and cited back to source records
- Prompt-injection defenses for ingested content (*passage quoting, instruction-like flags and citation validation exist, ADR-0024*); evaluation set built from real stored records (*a synthetic extraction evaluation set and scorer exist, ADR-0025*)

**Exit criteria:** AI summaries shown only with citations; evaluation results
documented; analysis queue isolated from ingestion.

---

## Phase 8: Hardening and release

- `identity` module: accounts, API keys, roles (if the feature set requires protection). *`identity_user` table exists (ADR-0017), without credentials; optional public API keys exist (ADR-0034).*
- OpenTelemetry tracing and metrics; dashboards for source health (*Prometheus metrics and suggested alerts exist, ADR-0037*)
- Performance work on globe rendering and spatial queries, guided by profiling (*benchmark and first round done, ADR-0037*)
- Production deployment target decided (ADR) and documented (*done: ADR-0037, docs/deployment*)
- Security review; dependency and license audit; 1.0 release process (*first security audit done (docs/security/audit-2026-12.md); dependency and licence audit and the v0.1.0 release process done (docs/releases/v0.1.0-readiness.md)*)

**Exit criteria:** documented deployment; security review findings resolved;
first tagged release.

---

## How to update this roadmap

Mark a phase complete only after its exit criteria have been verified. Move
items between phases in the same PR that changes the plan, and note why.
Update the "Current phase" line here and in CLAUDE.md together.
