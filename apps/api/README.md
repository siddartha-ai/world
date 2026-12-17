# apps/api: WorldNexus backend

Python package `worldnexus` (src layout). One codebase, several process roles:
FastAPI HTTP API, Celery workers, Celery beat. See
[ARCHITECTURE.md §4](../../docs/architecture/ARCHITECTURE.md#4-backend-architecture).

**Status: Phase 1.** App factory, settings, health endpoints and Alembic.
Run everything through the root `Makefile` (see
[docs/development.md](../../docs/development.md)). Config: `pyproject.toml`
(uv, Ruff, mypy strict, Pytest); exact versions in `uv.lock`.

```
src/worldnexus/
  core/       settings, logging, errors, shared utilities (never imports modules/)
  db/         engine + session factories, declarative Base (never imports modules/)
  modules/    one package per bounded context, created per roadmap phase
  workers/    Celery app factory and beat schedule (later in Phase 1)
  health.py   /health/live and /health/ready
  main.py     create_app() factory
alembic/      database migrations (single history for the monolith)
tests/
  unit/         pure logic, no I/O
  integration/  real PostGIS + Redis from docker compose
```
