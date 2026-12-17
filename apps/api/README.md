# apps/api: WorldNexus backend

Python package `worldnexus` (src layout). One codebase, several process roles:
FastAPI HTTP API, Celery workers, Celery beat. See
[ARCHITECTURE.md §4](../../docs/architecture/ARCHITECTURE.md#4-backend-architecture).

**Status: Phase 0.** Directory structure only; no code yet. Project setup
(`pyproject.toml`, uv, Ruff, mypy, Pytest) arrives in Phase 1.

```
src/worldnexus/
  core/       settings, logging, errors, shared utilities (never imports modules/)
  db/         engine + session factories, declarative Base (never imports modules/)
  modules/    one package per bounded context, created per roadmap phase
  workers/    Celery app factory and beat schedule
alembic/      database migrations (single history for the monolith)
tests/
  unit/         pure logic, no I/O
  integration/  real PostGIS + Redis from docker compose
```
