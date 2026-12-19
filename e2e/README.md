# e2e: end-to-end tests

Playwright journeys that exercise the whole system: the web app, the API,
PostGIS and Redis. The nine critical user journeys, the test data and the time
handling are described in [docs/testing.md](../docs/testing.md#critical-user-journeys-end-to-end).
Tests never call live third-party sources.

## Run with Docker (recommended)

```bash
make e2e
```

This:

1. recreates a separate `<POSTGRES_DB>_e2e` database and seeds it from the
   recorded GDELT export through the real pipeline (`python -m tests.e2e_seed`
   in `apps/api`);
2. starts `api-e2e` and `web-e2e` on that database (compose profile `e2e`);
3. runs Playwright in `mcr.microsoft.com/playwright:v1.66.1-noble` (same version
   as `package.json`), then stops the two services.

The HTML report is written to `e2e/playwright-report/` (open it with
`pnpm report`); traces and screenshots of failures go to `e2e/test-results/`.

## Run against servers you started yourself

With Node 24 and pnpm, an API on a seeded database and the web dev server:

```bash
cd apps/api && DATABASE_URL=... uv run python -m tests.e2e_seed     # prints the e2e database URL
cd apps/api && DATABASE_URL=<that URL> PUBLIC_API_RATE_LIMIT_PER_MINUTE=0 ANALYST_RATE_LIMIT_PER_MINUTE=0 uv run uvicorn worldnexus.main:create_app --factory --port 8001
cd apps/web && API_PROXY_TARGET=http://localhost:8001 pnpm exec vite --port 5174
cd e2e && pnpm install && E2E_BASE_URL=http://localhost:5174 pnpm exec playwright test
```

`pnpm exec playwright install chromium` downloads the browser if you have none;
`E2E_CHROMIUM_EXECUTABLE_PATH` points Playwright at an existing Chromium instead.

Checks: `pnpm typecheck`, `pnpm format:check`.
