# Local development

Everything runs in Docker Compose. Tested on x86_64 Linux and on linux/arm64
(the architecture Docker Desktop uses on Apple Silicon Macs). Design notes:
[ADR-0015](decisions/0015-local-dev-environment.md).

## 1. Install prerequisites

| Tool | Version | macOS (Apple Silicon) |
|---|---|---|
| Docker Desktop (Compose v2 included) | 4.x, Compose ≥ 2.24 | Download "Docker Desktop for Mac – Apple Silicon" from docker.com and start it once |
| make | any | Already present with Xcode Command Line Tools: `xcode-select --install` |
| Git | any | Included with the Command Line Tools |

On Windows, use [WSL](https://learn.microsoft.com/windows/wsl/install): turn on
your distribution in Docker Desktop (Settings → Resources → WSL integration),
run every command in its terminal, and clone into its home folder (`~`), not
`/mnt/c`, where file access is slow. `./setup.sh` does not need make; the
`make` commands do (`sudo apt install make`).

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
./setup.sh
```

[`setup.sh`](../setup.sh) checks Docker, creates `.env`, builds the images,
applies the migrations, starts everything and fetches the first events. In the
new `.env` it sets a random database password, moves a port to the next free one
if another program uses it, and turns on every data source that needs no API key
(their terms: [data-sources](data-sources/README.md); Open-Meteo's free API is
for non-commercial use only).

- `./setup.sh --no-data` leaves every data source off.
- `./setup.sh --env-only` only creates `.env`, to change it before starting.
- An existing `.env` is never changed, so it is safe to run again: to start
  WorldNexus, or after `git pull` (it rebuilds and migrates). New settings in
  `.env.example`, such as new data sources, are not added to your `.env`.

The same by hand:

```bash
cp -n .env.example .env # then edit .env and set your own POSTGRES_PASSWORD
                        # (URL-safe characters only; also update DATABASE_URL to match)
make dev                # builds images, starts db, redis, api, worker, beat, web; waits until healthy
make migrate            # applies database migrations
```

`.env` is git-ignored. Never commit it.

The `api`, `worker` and `beat` services also read `.env`, so data provider
settings (`PROVIDERS_*`, `PROVIDER_<SLUG>_*`; see [providers.md](providers.md))
set there reach them. After adding a provider entry point, rebuild the image
(`make dev`) so it is installed.

### Ingesting data

`setup.sh` turns on the providers that need no key when it creates `.env`.
Otherwise every provider is **off** until you enable it in `.env`, for example
`PROVIDER_USGS_EARTHQUAKES_ENABLED=true` (the three providers and their terms
are listed in [data-sources](data-sources/README.md); Open-Meteo's free API is
for non-commercial use only). Then either:

- restart the background services (`docker compose up -d worker beat`): beat
  polls each enabled provider on its interval (USGS 5 min, GDELT 15 min,
  Open-Meteo 1 h) and the worker ingests it; or
- ingest by hand now: `make ingest SOURCE=usgs-earthquakes` (`SOURCE=--all` for
  every enabled provider, `ARGS=list` to see them, `ARGS="runs usgs-earthquakes"`
  for recent runs and their statistics).

Every new or changed event is enriched, deduplicated and grouped during
ingestion ([enrichment.md](architecture/enrichment.md)). Events stored before
that existed are processed with `make ingest ARGS=enrich`
(`ARGS="enrich --stale"` also reprocesses events from an older enrichment version).

The `analysis-worker` service then runs the intelligence pipeline on new and
changed source records every minute (classification, entities, links,
evidence passages and summaries; [intelligence-pipeline.md](architecture/intelligence-pipeline.md)).
Run it by hand with `make analyze`, see its health with `make analyze ARGS=status`,
process records stored before it existed with `make analyze ARGS=backfill`
and retry dead jobs with `make analyze ARGS="retry --dead"`. It needs no
language model; to try one, set the `ANALYSIS_LLM_*` variables in `.env`
(`ANALYSIS_LLM_EXTRACTION=true` for categories, entities and statements).
`make analyze ARGS=evaluate` scores extraction on the synthetic evaluation set
([extraction-evaluation.md](architecture/extraction-evaluation.md)), and
`make analyze ARGS=evaluate-multilingual` scores language identification and
country names in other languages ([multilingual.md](architecture/multilingual.md)).
The AI Intelligence page (`/ai-intelligence`) answers questions from those
stored passages; without a model it quotes the best matches, and with
`ANALYSIS_LLM_ANALYST=true` the configured model writes cited answers
([ai-analyst.md](architecture/ai-analyst.md)).
For the admin API (`/api/v1/admin/pipeline`), set `ADMIN_API_TOKEN` to a long
random value (e.g. `openssl rand -hex 32`).

Nothing is fetched when the web app or the API is used. A provider that
returns nothing produces nothing: no placeholder events are ever created.

When `./setup.sh` or `make dev` returns, open:

| What | URL |
|---|---|
| Web app (Vite, hot reload) | http://localhost:5173 (proxies `/api` to the API service) |
| API docs (Swagger UI) | http://localhost:8000/api/v1/docs |
| OpenAPI document | http://localhost:8000/api/v1/openapi.json (or `make openapi`) |
| API liveness | http://localhost:8000/api/v1/health |
| API readiness (Postgres + Redis) | http://localhost:8000/api/v1/health/ready |
| Data provider status | http://localhost:8000/api/v1/providers (metadata, terms, budgets and health of each provider; see [providers.md](providers.md)) |
| Countries (ISO 3166-1) | http://localhost:8000/api/v1/countries |
| Events (search, filters, cursor pages) | http://localhost:8000/api/v1/events |
| Event points for the globe (GeoJSON) | http://localhost:8000/api/v1/events/points |
| Event categories | http://localhost:8000/api/v1/events/categories |
| Event counts and timeline (dashboard) | http://localhost:8000/api/v1/events/stats |
| Sources that reported events | http://localhost:8000/api/v1/events/sources |
| Other reports of one event | http://localhost:8000/api/v1/events/{id}/related |
| PostgreSQL | `localhost:5432` |
| Redis | `localhost:6379` |

All ports are bound to `127.0.0.1` only. Change them with `POSTGRES_PORT`,
`REDIS_PORT`, `API_PORT` and `WEB_PORT` in `.env`.

### Opening the app from a phone on the same Wi-Fi

`make dev-lan` starts the same stack but publishes the web port on all network
interfaces (`WEB_BIND_ADDRESS=0.0.0.0`) and prints the URL to open, for example
`http://192.168.1.20:5173`. The browser only talks to the Vite dev server: the
app calls the API at the page's own origin (`/api/...`) and Vite proxies it to
the `api` service, so the API, database and Redis stay bound to `127.0.0.1`
and no CORS change is needed.

1. Run `make dev-lan` on the computer.
2. Find its Wi-Fi address if the printed one is missing: `ipconfig getifaddr en0`
   on macOS (`en1` on some Macs), `hostname -I` on Linux.
3. If macOS asks whether Docker (or "com.docker.backend") may accept incoming
   network connections, choose **Allow**. If you missed it, allow Docker under
   System Settings → Network → Firewall → Options.
4. On the phone, connected to the same Wi-Fi (not mobile data, not a guest
   network that isolates devices), open `http://<that address>:5173`.

Browsers allow device notifications and "Copy link" only over HTTPS or on
`localhost`, so neither works at this address; the app says so.

Anyone on that network can open the dev app while it runs this way. Run
`make dev` again to go back to local-only.

## 3. Commands

| Command | What it does |
|---|---|
| `make dev` | Build and start all services, wait for health checks |
| `make test` | Migrate, then run backend unit + integration tests (Pytest, against real PostGIS and Redis), frontend tests (Vitest), MCP server tests and SDK tests. Database tests create and drop their own `worldnexus_test_*` databases, so your data is untouched |
| `make lint` | Ruff lint + format check + mypy strict (API, MCP server, Python SDK); ESLint + Prettier check + `tsc` (web, TypeScript SDK) |
| `make format` | Ruff fix + format; Prettier write |
| `make migrate` | `alembic upgrade head` |
| `make openapi` | Print the OpenAPI document (JSON) to stdout |
| `make api-client` | Regenerate the web app's typed API client (`apps/web/src/lib/api/openapi.json` and `schema.d.ts`) and the SDKs' snapshot and TypeScript types (`sdks/openapi.json`, `sdks/typescript/src/schema.ts`) from the backend. Run it after changing an API route or schema |
| `make ingest SOURCE=<slug>` | Run the ingestion pipeline for an enabled provider now (see above) |
| `make analyze` | Run the intelligence pipeline now (`ARGS=status`, `ARGS=backfill`, `ARGS="retry --dead"`, `ARGS="run --until-empty"`, `ARGS=evaluate`, `ARGS=evaluate-multilingual`, `ARGS=correlations`) |
| `make apikey` | Manage public API keys (`ARGS="create NAME"`, `ARGS=list`, `ARGS="revoke PREFIX"`; [public-api.md](api/public-api.md)) |
| `make risk` | Evaluate the risk indicator method on the recorded USGS catalogue (`ARGS="evaluate --window-days 7\|30\|90"`; [risk-intelligence.md](architecture/risk-intelligence.md)) |
| `make test-mcp` / `make lint-mcp` / `make format-mcp` | Test, lint or format the MCP server in `apps/mcp` ([mcp.md](api/mcp.md)); test and lint are part of `make test` and `make lint` |
| `make audit` | Optional security scans with pinned versions: Bandit, pip-audit, pnpm audit, Gitleaks. Needs internet ([audit-2026-12.md](security/audit-2026-12.md)) |
| `make test-sdk` / `make lint-sdk` / `make format-sdk` | Test, lint or format the Python and TypeScript SDKs and the CLI in `sdks/` ([sdks.md](api/sdks.md)); test and lint are part of `make test` and `make lint` |
| `make test-desktop` / `make lint-desktop` / `make format-desktop` | Test, lint or format the desktop app in `apps/desktop` ([desktop](desktop/README.md)); test and lint are part of `make test` and `make lint` |
| `make coverage` | Like `make test-api` and `make test-web`, with coverage reports: `apps/api/coverage/html/index.html` (+ `coverage.xml`) and `apps/web/coverage/index.html` (+ `lcov.info`). Rebuild the api image first if it predates this target (`docker compose build api`) |
| `make e2e` | Recreate the separate `<POSTGRES_DB>_e2e` database from the recorded GDELT export, start `api-e2e` and `web-e2e` on it and run the Playwright journeys in Microsoft's Playwright image; your development data is untouched ([testing.md](testing.md), [e2e/README.md](../e2e/README.md)) |
| `make test-live` | Optional: one real request to each provider, checks it still parses (needs internet, spends quota; never part of `make test`) |
| `make record-fixtures` | Optional: like `test-live`, and saves the responses under `apps/api/tests/fixtures/<slug>/recorded/` as recorded fixtures |
| `make down` | Stop and remove containers. Data volumes are kept |
| `make logs` / `make ps` | Follow logs / show status and health |

Editing files under `apps/api/src` reloads the API (restart `worker` and
`beat` to pick up changes there); editing `apps/web/src` hot-reloads the
browser.

After changing dependencies (`pyproject.toml`/`uv.lock` or
`package.json`/`pnpm-lock.yaml`), run `make dev` again: it rebuilds the images
and refreshes the container's `node_modules`.

## 4. Data

PostgreSQL data lives in the named volume `worldnexus_db-data`, Redis
(append-only file) in `worldnexus_redis-data`. Both survive `make down`.
To wipe them and start fresh: `docker compose down -v` (this deletes all local
data).

## 5. Troubleshooting

More problems and fixes: [troubleshooting.md](troubleshooting.md).

- **`Missing .env`**: run `./setup.sh`.
- **`db` never becomes healthy after an interrupted first start**: the very
  first start initializes the database. If it was interrupted, the volume can
  be left without the `worldnexus` database, and the health check reports that.
  Run `docker compose down -v` and `make dev` again.
- **Changed `POSTGRES_PASSWORD` after the first run**: the password is only
  applied when the volume is created. Change it back, or reset with
  `docker compose down -v`.
- **Port already in use**: set a different port in `.env`.

## Production

This guide covers local development only. Deploying to a server (production
images, HTTPS, database roles, backups, monitoring) is described in
[docs/deployment](deployment/README.md).
