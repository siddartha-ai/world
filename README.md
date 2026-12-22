# WorldNexus

**An open-source global intelligence platform.** WorldNexus brings together
global events, news, geospatial data, weather, financial information and
cybersecurity intelligence on an interactive 3D globe, with AI-assisted
analysis that always cites its sources.

> **Project status: Phase 1, walking skeleton (in progress).** The local
> development environment runs: PostGIS, Redis, a FastAPI backend with health
> endpoints and migrations, the initial database schema
> ([database.md](docs/architecture/database.md)), the canonical event format
> ([canonical-events.md](docs/architecture/canonical-events.md)), the external
> data provider framework with a provider status endpoint
> ([providers.md](docs/providers.md)), the first ingestion pipeline (GDELT
> events, USGS earthquakes, Open-Meteo forecasts, run by Celery workers;
> [data sources](docs/data-sources/README.md)), event enrichment and
> deterministic deduplication ([enrichment.md](docs/architecture/enrichment.md)),
> the intelligence processing pipeline (classification, entities, relationships,
> evidence passages and cited summaries; optional language models;
> [intelligence-pipeline.md](docs/architecture/intelligence-pipeline.md)),
> AI-assisted extraction with a measured evaluation set
> ([extraction-evaluation.md](docs/architecture/extraction-evaluation.md)),
> a grounded AI analyst that answers questions from stored records with
> citations and limitations ([ai-analyst.md](docs/architecture/ai-analyst.md)),
> an evidence and source verification engine (claims, supporting and
> contradicting evidence, independent origins, labels and history;
> [evidence-verification.md](docs/architecture/evidence-verification.md)),
> event correlation across categories with labelled, explained relationships
> and a knowledge graph view
> ([event-correlation.md](docs/architecture/event-correlation.md)),
> country intelligence profiles with sourced sections, timelines and comparison
> ([country-profiles.md](docs/architecture/country-profiles.md)),
> the Global Impact Graph linking events to countries, organizations,
> industries and each other with labelled evidence
> ([impact-graph.md](docs/architecture/impact-graph.md)),
> a Scenario Lab of transparent, deterministic what-if models whose results
> are always labelled hypothetical
> ([scenario-lab.md](docs/architecture/scenario-lab.md)),
> a historical replay of stored events with a density timeline that marks
> source polling gaps, globe playback, period comparison and CSV export
> ([historical-replay.md](docs/architecture/historical-replay.md)),
> a public REST API with feeds, an event stream, optional API keys and rate
> limits ([public-api.md](docs/api/public-api.md)),
> a read-only MCP server so AI assistants can query WorldNexus
> ([mcp.md](docs/api/mcp.md)),
> Python and TypeScript SDKs and a `worldnexus` command-line tool
> ([sdks.md](docs/api/sdks.md)),
> and a React + Vite frontend shell with its design system (tokens, themes,
> severity scale and accessible components;
> [design-system.md](docs/frontend/design-system.md)). Providers are off until you enable them. See the [roadmap](docs/roadmap.md).

## Principles

- **Every datum is attributable.** Source, link and fetch time on every record.
- **No invented data.** WorldNexus never fabricates or simulates live information.
- **AI output is labelled and cited.** Interpretation is kept apart from facts.
- **Simple to run and to change.** One modular monolith, one `docker compose up`.

## Tech stack

| Area | Choice |
|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS, shadcn/ui |
| Globe | globe.gl on Three.js |
| Backend | Python 3.13, FastAPI, Pydantic v2 |
| Data | PostgreSQL 18 + PostGIS (3.6 locally, see ADR-0015), SQLAlchemy 2, Alembic |
| Background work | Celery + Redis |
| Testing | Pytest, Vitest, Playwright |
| Local environment | Docker Compose |

Why each was chosen: [docs/decisions](docs/decisions/README.md).

## Repository layout

```
apps/api/      Python backend (FastAPI + Celery), package `worldnexus`
apps/web/      React + TypeScript frontend
e2e/           Playwright end-to-end tests
docs/          Architecture, ADRs, roadmap, data-source notes
infra/         Dockerfiles, Caddyfile and database init scripts
scripts/       Operator scripts (backup, restore)
```

Full structure and rationale: [docs/architecture/ARCHITECTURE.md](docs/architecture/ARCHITECTURE.md).

## Getting started

Prerequisites: Git, `make`, and Docker with Compose v2 (Docker Desktop on
macOS, including Apple Silicon). Everything else runs in containers.

```bash
git clone https://github.com/siddartha-ai/world.git worldnexus
cd worldnexus
cp .env.example .env        # then set your own local password in .env
make dev                    # build and start db, redis, api, worker, beat, web; waits until healthy
make migrate                # apply database migrations
```

Then open http://localhost:5173 (web) and http://localhost:8000/api/v1/docs (API).

| Command | What it does |
|---|---|
| `make dev` | Build and start all services |
| `make test` | Backend (Pytest, real PostGIS + Redis), frontend (Vitest), MCP server and SDK tests |
| `make lint` | Ruff, mypy strict, ESLint, Prettier check, `tsc` |
| `make format` | Ruff and Prettier auto-format |
| `make migrate` | Apply Alembic migrations |
| `make api-client` | Regenerate the web app's and SDKs' API types after an API change |
| `make ingest SOURCE=<slug>` | Ingest an enabled provider now (`SOURCE=--all`, `ARGS=list`, `ARGS=enrich` to enrich older events) |
| `make analyze` | Run the intelligence pipeline now (`ARGS=status`, `ARGS=backfill`, `ARGS="retry --dead"`, `ARGS=evaluate`, `ARGS=correlations`) |
| `make apikey` | Manage public API keys (`ARGS="create NAME"`, `ARGS=list`, `ARGS="revoke PREFIX"`) |
| `make risk` | Evaluate the risk indicator method on the recorded USGS catalogue (`ARGS="evaluate --window-days 7\|30\|90"`) |
| `make test-mcp` / `make lint-mcp` | Test / lint the MCP server in `apps/mcp` (both also run in `make test` / `make lint`) |
| `make audit` | Optional security scans: Bandit, pip-audit, pnpm audit, Gitleaks (needs internet; [audit report](docs/security/audit-2026-12.md)) |
| `make test-sdk` / `make lint-sdk` | Test / lint the Python and TypeScript SDKs and the CLI in `sdks/` (both also run in `make test` / `make lint`) |
| `make test-desktop` / `make lint-desktop` | Test / lint the desktop app in `apps/desktop` ([docs/desktop](docs/desktop/README.md); both also run in `make test` / `make lint`) |
| `make coverage` | Backend and frontend tests with coverage reports in `apps/api/coverage/` and `apps/web/coverage/` |
| `make e2e` | Playwright end-to-end journeys on a separate database seeded from recorded data ([testing.md](docs/testing.md)) |
| `make down` | Stop containers (data volumes are kept) |

Full installation guide, ports and troubleshooting:
[docs/development.md](docs/development.md).

### Deploying

`docker-compose.prod.yml` runs WorldNexus on one server with automatic HTTPS
(Caddy), non-root containers, separate database roles and Prometheus metrics.
Guides for a VPS and for managed hosting, plus backups, restore and rollback:
[docs/deployment](docs/deployment/README.md).

## Documentation

- [Local development](docs/development.md)
- [Testing strategy](docs/testing.md)
- [Deployment and operations](docs/deployment/README.md)
- [Architecture](docs/architecture/ARCHITECTURE.md)
- [Architecture decision records](docs/decisions/README.md)
- [Frontend design system](docs/frontend/design-system.md)
- [Roadmap](docs/roadmap.md)
- [Data source policy](docs/data-sources/README.md)
- [Engineering instructions (CLAUDE.md)](CLAUDE.md)

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) and
follow the [Code of Conduct](CODE_OF_CONDUCT.md). To report a vulnerability,
see [SECURITY.md](SECURITY.md); please do not open a public issue.

## License

WorldNexus code is licensed under the [Apache License 2.0](LICENSE). Data
retrieved from third-party sources remains subject to each source's own terms,
documented in [docs/data-sources](docs/data-sources/README.md).
