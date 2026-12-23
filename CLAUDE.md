# CLAUDE.md: WorldNexus engineering instructions

These instructions apply to every contributor, human or AI, working in this
repository. Read them before making changes. When these instructions and a
request conflict, raise the conflict instead of silently picking one.

## 1. What this project is

WorldNexus is an open-source (Apache-2.0) global intelligence platform:
global events, news, geospatial data, weather, financial information,
cybersecurity intelligence and AI-powered event analysis, shown on a 3D globe.

- Architecture: [docs/architecture/ARCHITECTURE.md](docs/architecture/ARCHITECTURE.md)
- Decisions: [docs/decisions/](docs/decisions/README.md)
- Roadmap and current phase: [docs/roadmap.md](docs/roadmap.md)

**Current phase: Phase 2 (events core and the globe) in progress; Phase 1 done. Local dev environment, API foundation, initial database schema, canonical event format, provider framework, first ingestion pipeline, event enrichment/deduplication, the frontend design system, the application shell, the intelligence processing pipeline, AI-assisted extraction, the grounded AI analyst, evidence/source verification and event correlation with the knowledge graph, country intelligence profiles, the Global Impact Graph, the events read API with the 3D globe, the Global Overview dashboard, the event explorer, the Scenario Lab, historical event replay, the public REST API (feeds, event stream, API keys, rate limits), the read-only MCP server, the Python/TypeScript SDKs with the `worldnexus` CLI, the first security audit (docs/security/audit-2026-12.md), the automated test strategy with Playwright journeys, resilience tests and coverage reports (docs/testing.md) and production deployment with metrics, a performance benchmark and operations guides (docs/deployment/) done; v0.1.0 release prepared (docs/releases/); the plugin system for providers, classifiers and map layers (docs/plugins/), multilingual intelligence (docs/architecture/multilingual.md), the mobile companion (docs/frontend/mobile.md), transparent risk indicators (docs/architecture/risk-intelligence.md), the desktop app (docs/desktop/) and the seven domain pages with news headlines (docs/frontend/domains.md) done.**
Update this line when the phase changes.

## 2. Non-negotiable rules

1. **Never hardcode credentials.** No secrets in code, tests, fixtures, docs,
   logs, commit messages or frontend bundles. Configuration comes from
   environment variables via the typed `Settings` class. Add every new
   variable to `.env.example` with a safe placeholder.
2. **Never invent live data.** Do not fabricate, simulate or "fill in" events,
   prices, weather, vulnerabilities or any real-world data. Fixtures are
   labelled `fixture`, live under test/fixture paths, and come from recorded
   real responses with a capture note. If data is unavailable, show that it is
   unavailable. See [ADR-0010](docs/decisions/0010-data-provenance.md).
3. **Never claim tests pass without executing them.** Report exactly which
   commands were run and their result. If you could not run something, say so.
4. **Keep documentation synchronized with implementation.** A change that
   alters behavior, configuration, structure or a decision updates the
   relevant docs (README, ARCHITECTURE.md "implemented" markers, ADRs,
   `.env.example`, roadmap) in the same change.
5. **Do not implement future modules prematurely.** Build only what the
   current roadmap phase needs. No speculative abstractions, empty services or
   placeholder endpoints for later phases.
6. **Inspect before you overwrite.** Read existing files before replacing
   them. Never delete or rewrite useful work without understanding it.
7. **Every external source is documented before its connector merges**:
   license, terms, attribution, rate limits, in `docs/data-sources/<source>.md`.

## 3. Architecture rules

- **Modular monolith** ([ADR-0002](docs/decisions/0002-modular-monolith.md)).
  Backend modules live in `apps/api/src/worldnexus/modules/<name>/`.
- A module imports another module **only** through `worldnexus.modules.<other>`
  (its `__init__.py`). Never import another module's `models`, `repository`
  or other internals.
- A module owns its tables, named `<module>_<entity>`. Cross-module foreign
  keys only into the spine: `events`, `geo` and `sources` (ADR-0017), declared
  by table name. No ORM relationships across modules.
- `core/` and `db/` never import from `modules/`. No cyclic module imports.
- Layering inside a module: `router.py` / `tasks.py` → `service.py` →
  `repository.py` → `models.py`. Routers: no business logic, no SQL.
  Services: no FastAPI/HTTP types. All SQL lives in repositories.
- Frontend features live in `apps/web/src/features/<feature>/` and import other
  features only via their `index.ts`. `components/ui/` holds domain-free
  shadcn/ui primitives. UI follows [docs/frontend/design-system.md](docs/frontend/design-system.md):
  semantic token utilities only, no raw or arbitrary colors.
- Any new runtime dependency, process, data store or boundary change needs an
  ADR in the same pull request.

## 4. Code standards

### Python (apps/api)
- Python 3.13+, full type annotations, `mypy --strict` clean. No bare `Any`
  without a comment explaining why.
- Ruff for lint and format. Pydantic v2 for all external data and settings.
- SQLAlchemy 2.x typed `Mapped[]` models; every schema change has an Alembic
  migration.
- psycopg 3 driver (`postgresql+psycopg://`); async sessions from `worldnexus.db`
  in the API and in Celery tasks, which run async services with `asyncio.run`
  (ADR-0020).
- Celery tasks are thin, idempotent and call services.
- Times are timezone-aware UTC. Coordinates WGS 84 / SRID 4326; GeoJSON order
  `[lon, lat]`; name `lat`/`lon` parameters explicitly.

### TypeScript (apps/web)
- `strict: true`. No `any`; prefer `unknown` plus narrowing.
- Function components and hooks. Server state via TanStack Query hooks that
  wrap the generated API client; never hand-write API types.
- Tailwind for styling; reuse shadcn/ui primitives before writing new ones.
- Never render source content with `dangerouslySetInnerHTML`.
- Accessibility: keyboard reachable, labelled controls, a non-WebGL view of
  globe data.

### General
- Prefer small, reusable, single-purpose functions and components.
- Avoid unnecessary dependencies. Before adding one, check whether the
  standard library or an existing dependency covers it; justify it in the PR.
- Treat all feed content as untrusted input: validate, bound lengths, sanitize.
- Outbound HTTP: explicit timeouts, size limits, retries with backoff,
  host allowlist from the source registry.
- Log structured JSON; never log secrets or full tokens.

## 5. Testing

| What | Tool | Where |
|---|---|---|
| Backend unit + integration | Pytest | `apps/api/tests/{unit,integration}` |
| Connector contract tests | Pytest + recorded fixtures | `apps/api/tests/fixtures/<source>/` |
| Frontend unit/component | Vitest + Testing Library | `apps/web/tests`, or colocated `*.test.tsx` |
| MCP server (protocol, stdio) | Pytest | `apps/mcp/tests` |
| SDKs and CLI | Pytest, Vitest | `sdks/python/tests`, `sdks/typescript/tests` |
| Plugins | Pytest + `worldnexus.plugins.testing` | `plugins/<plugin>/tests` |
| Desktop app | Vitest, Playwright (Electron) | `apps/desktop/tests` |
| End-to-end | Playwright | `e2e/` (journeys in [docs/testing.md](docs/testing.md)) |

- Integration tests use real PostGIS and Redis from `docker compose`, not mocks.
- Tests never call live third-party services. The optional smoke tests in
  `tests/live` (marked `live`) do, and only run with `--run-live`
  (`make test-live`, `make record-fixtures`).
- New behavior ships with tests. Bug fixes ship with a regression test.
- After a failure, re-run the failing tests while fixing; run the full suite
  before declaring the change done.

## 6. Commands

All commands run inside docker compose (see [docs/development.md](docs/development.md)).
Commands marked *(Phase 1)* do not exist yet; do not pretend they work.

```bash
./setup.sh              # first run and restarts: create .env if missing, build, migrate, start (tests: scripts/test-setup.sh)
make dev                # build + start db, redis, api, web; waits for health checks
make dev-lan            # same, web port also reachable from your Wi-Fi (phone testing)
make migrate            # alembic upgrade head
make ingest SOURCE=usgs-earthquakes   # run ingestion for an enabled provider now
make analyze            # run the intelligence pipeline now (ARGS=status, ARGS="retry --dead", ARGS=correlations, ARGS=evaluate-multilingual)
make apikey ARGS="create NAME"   # public API keys (ARGS=list, ARGS="revoke PREFIX")
make risk               # evaluate the risk indicator method on the recorded USGS catalogue (ARGS="evaluate --window-days 7|30|90")
make test-mcp           # MCP server tests (apps/mcp); also make lint-mcp, make format-mcp
make test-sdk           # SDK + CLI tests (sdks/); also make lint-sdk, make format-sdk
make test-plugins       # a plugin's tests (PLUGIN=multilingual-hazards); also make lint-plugins, format-plugins
make test-desktop       # desktop app unit tests (apps/desktop); also make lint-desktop, format-desktop
make coverage           # backend + frontend tests with coverage reports (apps/*/coverage/)
make e2e                # Playwright journeys on a separate database seeded from recorded data
make audit              # optional security scans (Bandit, pip-audit, pnpm audit, Gitleaks; needs internet)
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build   # production (docs/deployment/)
scripts/backup.sh       # production database backup (scripts/restore.sh restores)
make openapi            # print the OpenAPI document (JSON)
make api-client         # regenerate the web app's and SDKs' API types from it (after API changes)
make test               # pytest (unit + integration, real PostGIS/Redis) + vitest
make lint               # ruff check, ruff format --check, mypy strict; eslint, prettier --check, tsc
make format             # ruff fix + format; prettier --write
make down               # stop (docker compose down -v also deletes local data)

# Single commands inside the containers:
docker compose run --rm --no-deps api pytest tests/unit
docker compose run --rm --no-deps web pnpm test
docker compose --profile e2e run --rm e2e   # Playwright only (after make e2e has seeded)
```

When a command becomes real, remove its *(Phase 1)* marker here and in README.

## 7. Workflow

- Branch from `main`: `feat/…`, `fix/…`, `docs/…`, `chore/…`.
- Conventional Commits (`feat(events): add bbox filter`), DCO sign-off (`-s`).
- Small pull requests, one concern each. PR description lists: what changed,
  why, which tests were run and their real output, docs updated.
- Do not commit generated build output, `.env`, local databases or editor files.
