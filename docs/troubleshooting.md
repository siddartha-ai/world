# Troubleshooting

Problems people hit when installing, developing or deploying WorldNexus, and
what to do. If yours is not here, ask in
[GitHub Discussions](community/README.md#asking-questions) or open a
[bug report](https://github.com/siddartha-ai/world/issues/new/choose).

## Installing and starting

**`make: *** Missing .env`**
: Run `./setup.sh`. It creates `.env` and starts everything.

**`Setup stopped: this computer already has a WorldNexus database`**
: The folder has no `.env`, but an earlier install left its database, whose
  password is in that install's `.env`. Copy that file here, or delete the old
  data with the two commands the message shows and run `./setup.sh` again.

**`Cannot connect to the Docker daemon`**
: Docker is not running. Start Docker Desktop (macOS/Windows) or
  `sudo systemctl start docker` (Linux).

**`port is already allocated` / `address already in use`**
: `setup.sh` picks free ports when it creates `.env`; this happens when a port
  is taken later. Another program uses 5432, 6379, 8000 or 5173 (often a local PostgreSQL or
  Redis, for example from Homebrew). Set `POSTGRES_PORT` (such as 5433),
  `REDIS_PORT`, `API_PORT` or `WEB_PORT` to a free port in `.env`, update `DATABASE_URL`, `REDIS_URL` and `CORS_ALLOW_ORIGINS` to match, and run
  `make dev` again.

**`make dev` waits, then a service is `unhealthy`**
: `make ps` shows which; `docker compose logs <service>` shows why. The
  database health check fails if `POSTGRES_DB` does not exist, usually after
  changing it with an existing volume (see the next item).

**Changed `POSTGRES_PASSWORD` and now authentication fails**
: The password is applied only when the database volume is first created.
  Change it back, or delete local data with `docker compose down -v` and run
  `make dev` and `make migrate` again.

**Slow builds or containers killed on macOS**
: Give Docker Desktop at least 4 GB of memory (Settings → Resources). Every
  image has a native Apple Silicon build; no Rosetta setting is needed.

**`relation "…" does not exist` in API errors**
: Migrations have not run: `make migrate`.

## Data

**The globe and lists are empty**
: WorldNexus never shows sample data, and every provider is off unless
  `./setup.sh` created your `.env`. Enable one in `.env` (for example
  `PROVIDER_GDELT_EVENTS_ENABLED=true`), then `make ingest SOURCE=gdelt-events`.
  Events appear within the selected time range (default: last 24 hours).

**A domain page (Finance, Technology…) has no headlines**
: Set `PROVIDER_GDELT_ARTICLES_ENABLED=true` in `.env` and restart, then
  `make ingest SOURCE=gdelt-articles` to fill it now. After an upgrade run
  `make migrate` first. The page's Sources panel shows the state of each source.

**`make ingest` reports `connection_error`**
: The container cannot reach the source. Check your internet connection,
  proxy and firewall. Behind a corporate proxy, pass `HTTPS_PROXY` to the
  containers through `.env`, and use an address the containers can reach (not
  `127.0.0.1`, which means the container itself).

**A provider shows `rate_limited` or `down`**
: `GET /api/v1/providers` (or the Developer Platform page) shows the last
  error and when it will retry. Providers back off automatically; lower the
  poll frequency with `PROVIDER_<SLUG>_POLL_INTERVAL_SECONDS` if it persists.

**Events stay unanalysed**
: The `analysis-worker` processes new records every minute. `make analyze
  ARGS=status` shows queued, failed and dead jobs; `make analyze ARGS="retry
  --dead"` retries parked ones.

## Frontend

**The globe is blank or says "The 3D globe needs WebGL"**
: The browser has WebGL turned off or no GPU acceleration. Use the List view
  (button above the globe), or enable hardware acceleration in the browser.

## Tests

**Integration tests fail with connection errors**
: They need the compose database and Redis: `make test` starts them. Running
  `pytest` directly needs `DATABASE_URL` and `REDIS_URL` pointing at them.

**OpenAPI snapshot test fails after an API change**
: Regenerate the clients: `make api-client`, and commit the changed files.

**`make e2e` fails on the first run**
: It builds a Playwright image and seeds a separate database; see
  [testing.md](testing.md) for running a single journey and reading traces.

## Production

**HTTPS does not work right after deployment**
: Caddy gets a certificate once DNS for `DOMAIN` points at the server and
  ports 80 and 443 are reachable. `docker compose -f docker-compose.prod.yml
  logs caddy` shows the ACME progress.

**A service refuses to start with "not allowed when ENVIRONMENT=production"**
: A production safety check failed; the message names the setting. See
  [deployment/README.md](deployment/README.md#configuration).

**`migrate` exits with an error and nothing else starts**
: By design: the API waits for migrations. `docker compose -f
  docker-compose.prod.yml logs migrate` shows the failing step.

More: [deployment/operations.md](deployment/operations.md).
