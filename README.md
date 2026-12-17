# WorldNexus

**An open-source global intelligence platform.** WorldNexus brings together
global events, news, geospatial data, weather, financial information and
cybersecurity intelligence on an interactive 3D globe, with AI-assisted
analysis that always cites its sources.

> **Project status: Phase 0, foundation.** This repository currently contains
> the architecture, decision records, roadmap, contributor guidelines and local
> infrastructure (PostGIS + Redis). There is no application code yet, so there
> is nothing to run beyond the database and cache. See the
> [roadmap](docs/roadmap.md) for what comes next.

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
| Data | PostgreSQL 18 + PostGIS 3.7, SQLAlchemy 2, Alembic |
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
infra/         Dockerfiles and database init scripts
scripts/       Developer scripts
```

Full structure and rationale: [docs/architecture/ARCHITECTURE.md](docs/architecture/ARCHITECTURE.md).

## Getting started

Prerequisites: Git, Docker with Compose v2. From Phase 1 you will also need
[uv](https://docs.astral.sh/uv/) (Python) and [pnpm](https://pnpm.io/) (Node.js).

```bash
git clone <repository-url> worldnexus
cd worldnexus
cp .env.example .env        # then set your own local passwords in .env
docker compose up -d        # starts PostGIS and Redis
docker compose ps           # both services should report "healthy"
```

Stop with `docker compose down`. Add `-v` to also delete local data volumes.

Backend, frontend and test commands arrive in Phase 1 and will be documented
here when they exist.

## Documentation

- [Architecture](docs/architecture/ARCHITECTURE.md)
- [Architecture decision records](docs/decisions/README.md)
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
