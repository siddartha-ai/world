# ADR-0015: Containerized local development on multi-arch images

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** WorldNexus maintainers
- **Amends:** [ADR-0005](0005-postgresql-postgis.md) (local database image)

## Context

Contributors must be able to run the whole stack on Apple Silicon macOS
(arm64) as well as x86_64 Linux, with as few host tools as possible.

While building the Phase 1 environment we checked the published platforms of
every image (`docker buildx imagetools inspect`, 2026-12-17):

| Image | amd64 | arm64 |
|---|---|---|
| `postgis/postgis:18-3.7` (named in ADR-0005) | yes | **no** |
| `imresamu/postgis:18-3.6-trixie` | yes | yes |
| `redis:8.12-alpine`, `python:3.13-slim-trixie`, `node:24-alpine` | yes | yes |

The official `postgis/postgis` image is amd64-only, so on a Mac it would run
under emulation: slow, and with platform warnings on every start.

## Decision

1. **Database image:** `imresamu/postgis:18-3.6-trixie`. It is built from the
   same `postgis/docker-postgis` sources by a PostGIS docker maintainer, on the
   official `postgres:18-trixie` base, and publishes native arm64 and amd64
   builds. This means **PostGIS 3.6** locally instead of 3.7. Nothing in
   Phase 1 or 2 depends on 3.7 features.
2. **Application services run in containers too.** `docker compose` runs
   `db`, `redis`, `api` (FastAPI with `--reload`) and `web` (Vite dev server).
   Source is bind-mounted; dependencies live in the image (`/opt/venv`) or an
   anonymous volume (`node_modules`), so host and container never share
   platform-specific binaries.
3. **A root `Makefile` is the command interface:** `make dev`, `test`, `lint`,
   `format`, `migrate`, `down` (plus `logs`, `ps`, `help`). Every target runs
   inside compose, so the only host requirements are Docker and `make`. `uv` and
   `pnpm` on the host are optional, for editor integration.
4. **Health checks gate start-up.** `db` is healthy only when the real
   database answers a query over TCP; `redis` on `PING`; `api` on
   `/api/v1/health` (was `/health/live`; see ADR-0016); `web` on its index page. `api` waits for healthy `db` and
   `redis`; `make dev` waits for all four.
5. Images are pinned to a minor version (`redis:8.12`, `python:3.13`,
   `node:24`); application dependencies are pinned exactly in `uv.lock` and
   `pnpm-lock.yaml`.

## Consequences

- One command starts a working stack on Apple Silicon and x86_64, with no
  emulation.
- The `imresamu/postgis` image is updated less often than the official one: on
  2026-12-17 its newest build (February 2026) ships PostgreSQL 18.1 and PostGIS
  3.6.1. Acceptable for local development; revisit when the official image
  publishes arm64, or if a needed fix is missing. CI (amd64) may use
  `postgis/postgis` if it needs a newer PostGIS, as long as tests do not rely
  on 3.7-only features.
- Dev containers run as root so formatters can write to the bind mount on any
  host. These images are for development only; production images are decided
  in Phase 8.
- Integration tests currently run against the development database (they are
  read-only). A separate test database is needed once tests write data.

## Alternatives considered

- **`postgis/postgis` under emulation on Macs:** works, but slow and noisy.
- **Our own image (`postgres:18` + `postgresql-18-postgis-3` from PGDG):**
  native everywhere and always current, but it adds a Dockerfile to maintain
  and could not be built and verified in the environment where this change was
  made. A good fallback if the chosen image stops being maintained.
- **`ghcr.io/baosystems/postgis:18-3.7`:** multi-arch and PostGIS 3.7, but
  could not be pulled and verified when this change was made.
- **Run api and web on the host, only db and redis in Docker:** faster file
  watching, but every contributor needs Python 3.13, uv, Node 24 and pnpm at
  matching versions.
