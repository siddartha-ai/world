# apps/api: WorldNexus backend

Python package `worldnexus` (src layout). One codebase, several process roles:
FastAPI HTTP API, Celery workers, Celery beat. See
[ARCHITECTURE.md §4](../../docs/architecture/ARCHITECTURE.md#4-backend-architecture).

**Status: Phase 1.** App factory, settings, structured logging, request IDs,
Problem Details errors, CORS, async DB + Redis via dependency injection,
`/api/v1/health` and `/api/v1/health/ready`, Alembic, and the initial
database schema with repositories
([database.md](../../docs/architecture/database.md),
[ADR-0017](../../docs/decisions/0017-initial-domain-schema.md)), and the
canonical event format with validation and storage
([canonical-events.md](../../docs/architecture/canonical-events.md),
[ADR-0018](../../docs/decisions/0018-canonical-event-format.md)), and the
external data provider framework with `/api/v1/providers`
([providers.md](../../docs/providers.md),
[ADR-0019](../../docs/decisions/0019-provider-framework.md)), and the
ingestion pipeline with the GDELT, USGS and Open-Meteo providers, Celery
worker and beat, and `python -m worldnexus.ingest`
([ADR-0020](../../docs/decisions/0020-ingestion-pipeline.md),
[data sources](../../docs/data-sources/README.md)), and event enrichment and
deterministic deduplication
([enrichment.md](../../docs/architecture/enrichment.md),
[ADR-0021](../../docs/decisions/0021-enrichment-and-deduplication.md)). Conventions:
[ADR-0016](../../docs/decisions/0016-api-foundation-conventions.md).
Run everything through the root `Makefile` (see
[docs/development.md](../../docs/development.md)). Config: `pyproject.toml`
(uv, Ruff, mypy strict, Pytest); exact versions in `uv.lock`.

```
src/worldnexus/
  api/        middleware, error handlers, response envelope, dependencies
    v1/       routers mounted at /api/v1 (health, sources' /providers)
  core/       settings, JSON logging, AppError, request context (never imports modules/)
  db/         engine + session factories, declarative Base, column mixins,
              spatial helpers, Repository base (never imports modules/)
  modules/    one package per bounded context: identity, geo, sources, events,
              analysis (models.py + repository.py; events also has the
              canonical schemas.py, taxonomy.py and service.py, the
              ingestion pipeline ingestion.py, enrichment.py, dedup.py and
              processing.py, Celery tasks.py and the providers in connectors/;
              geo has ISO 3166 matching in iso3166.py; sources has the provider framework in
              providers/, ingestion bookkeeping in ingestion.py and router.py)
  schema.py   imports every module's models for Alembic and tests only
  workers/    Celery app factory, beat schedule and the ping task
  main.py     create_app() factory
  openapi.py  `python -m worldnexus.openapi` prints the OpenAPI document
  ingest.py   `python -m worldnexus.ingest` runs ingestion (and `enrich`) by hand
alembic/      database migrations (single history for the monolith)
tests/
  unit/         pure logic, no I/O
  integration/  real PostGIS + Redis from docker compose
    db/         schema tests on a throwaway, freshly migrated database
  live/         optional live provider smoke tests (skipped unless --run-live)
  fixtures/     test data; synthetic_events.py is SYNTHETIC and mock_providers.py
                holds MOCK providers on example.org, both labelled fixture;
                <slug>/ holds each provider's fixtures with a README capture
                note (gdelt-events, gdelt-articles, cisa-kev,
                gdacs-alerts, nws-alerts and nvd-cves: recorded; usgs-earthquakes and open-meteo:
                labelled SYNTHETIC until recorded)
```
