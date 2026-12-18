# Local development

Everything runs in Docker Compose. Tested on x86_64 Linux and on linux/arm64
(the architecture Docker Desktop uses on Apple Silicon Macs). Design notes:
[ADR-0015](decisions/0015-local-dev-environment.md).

## 1. Install prerequisites

| Tool | Version | macOS (Apple Silicon) |
|---|---|---|
| Docker Desktop (Compose v2 included) | 4.x, Compose ≥ 2.20 | Download "Docker Desktop for Mac – Apple Silicon" from docker.com and start it once |
| make | any | Already present with Xcode Command Line Tools: `xcode-select --install` |
| Git | any | Included with the Command Line Tools |

Optional, only if you want editor integration (autocomplete, inline lint) for
code that otherwise runs in containers:

- [uv](https://docs.astral.sh/uv/) ≥ 0.11.32 (`brew install uv`), then `cd apps/api && uv sync`
- Node.js 24 LTS and pnpm 10 (`brew install node@24 && corepack enable`), then `cd apps/web && pnpm install`

On Apple Silicon, no Rosetta or emulation setting is needed: every image used
has a native arm64 build. Give Docker Desktop at least 4 GB of memory.

## 2. First run

```bash
git clone https://github.com/siddartha-ai/world.git worldnexus
cd worldnexus
cp .env.example .env    # then edit .env and set your own POSTGRES_PASSWORD
                        # (URL-safe characters only; also update DATABASE_URL to match)
make dev                # builds images, starts db, redis, api, web; waits until healthy
make migrate            # applies database migrations
```

`.env` is git-ignored. Never commit it.

The `api` service also reads `.env`, so data provider settings
(`PROVIDERS_*`, `PROVIDER_<SLUG>_*`; see [providers.md](providers.md)) set there
reach it. After adding a provider entry point, rebuild the image (`make dev`)
so it is installed.

When `make dev` returns, open:

| What | URL |
|---|---|
| Web app (Vite, hot reload) | http://localhost:5173 |
| API docs (Swagger UI) | http://localhost:8000/api/v1/docs |
| OpenAPI document | http://localhost:8000/api/v1/openapi.json (or `make openapi`) |
| API liveness | http://localhost:8000/api/v1/health |
| API readiness (Postgres + Redis) | http://localhost:8000/api/v1/health/ready |
| Data provider status | http://localhost:8000/api/v1/providers (empty until a provider is added; see [providers.md](providers.md)) |
| PostgreSQL | `localhost:5432` |
| Redis | `localhost:6379` |

All ports are bound to `127.0.0.1` only. Change them with `POSTGRES_PORT`,
`REDIS_PORT`, `API_PORT` and `WEB_PORT` in `.env`.

## 3. Commands

| Command | What it does |
|---|---|
| `make dev` | Build and start all services, wait for health checks |
| `make test` | Migrate, then run backend unit + integration tests (Pytest, against real PostGIS and Redis) and frontend tests (Vitest). Database tests create and drop their own `worldnexus_test_*` databases, so your data is untouched |
| `make lint` | Ruff lint + format check + mypy strict; ESLint + Prettier check + `tsc` |
| `make format` | Ruff fix + format; Prettier write |
| `make migrate` | `alembic upgrade head` |
| `make openapi` | Print the OpenAPI document (JSON) to stdout |
| `make down` | Stop and remove containers. Data volumes are kept |
| `make logs` / `make ps` | Follow logs / show status and health |

Editing files under `apps/api/src` reloads the API; editing `apps/web/src`
hot-reloads the browser.

After changing dependencies (`pyproject.toml`/`uv.lock` or
`package.json`/`pnpm-lock.yaml`), run `make dev` again: it rebuilds the images
and refreshes the container's `node_modules`.

## 4. Data

PostgreSQL data lives in the named volume `worldnexus_db-data`, Redis
(append-only file) in `worldnexus_redis-data`. Both survive `make down`.
To wipe them and start fresh: `docker compose down -v` (this deletes all local
data).

## 5. Troubleshooting

- **`Missing .env`**: run `cp .env.example .env`.
- **`db` never becomes healthy after an interrupted first start**: the very
  first start initializes the database. If it was interrupted, the volume can
  be left without the `worldnexus` database, and the health check reports that.
  Run `docker compose down -v` and `make dev` again.
- **Changed `POSTGRES_PASSWORD` after the first run**: the password is only
  applied when the volume is created. Change it back, or reset with
  `docker compose down -v`.
- **Port already in use**: set a different port in `.env`.
