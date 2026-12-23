# WorldNexus developer commands. Everything runs inside docker compose, so the
# only host requirements are Docker (with Compose v2) and make.
# Run `make help` for the list.

COMPOSE ?= docker compose
API_RUN := $(COMPOSE) run --rm --no-deps api
WEB_RUN := $(COMPOSE) run --rm --no-deps web
MCP_RUN := $(COMPOSE) run --rm --no-deps --user root mcp
SDK_PY_RUN := $(COMPOSE) run --rm --no-deps sdk-python
# Plugins run in the api image (they need the server), with ./plugins mounted (ADR-0038).
PLUGIN ?= multilingual-hazards
PLUGINS_RUN := $(COMPOSE) run --rm --no-deps --user root -v "$(CURDIR)/plugins:/plugins" \
	-w /plugins/$(PLUGIN) -e PYTHONPATH=src api
SDK_TS_RUN := $(COMPOSE) run --rm --no-deps sdk-typescript
DESKTOP_RUN := $(COMPOSE) run --rm --no-deps desktop
# Recipes run in /bin/sh, which on macOS is bash 3.2: it reads a quote inside a
# double-quoted $${...} as the start of a string, so keep quotes out of them.
UP_HINT := { echo ""; \
	echo "  Start-up failed. If the error above says a port is in use or already allocated,"; \
	echo "  another program has it (5432 is often a local PostgreSQL). Set a free port in .env,"; \
	echo "  such as POSTGRES_PORT=5433 (or REDIS_PORT, API_PORT, WEB_PORT), and try again."; \
	echo "  Other causes: docs/troubleshooting.md"; exit 1; }

.DEFAULT_GOAL := help
.PHONY: help dev dev-lan down logs ps migrate test test-api test-web test-mcp test-sdk lint lint-api lint-web lint-mcp \
	lint-sdk format format-api format-web format-mcp format-sdk test-desktop lint-desktop format-desktop test-plugins lint-plugins format-plugins audit coverage e2e openapi api-client check-env ingest analyze risk apikey test-live record-fixtures

help: ## Show available commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  %-10s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

check-env:
	@test -f .env || { echo "Missing .env. Run ./setup.sh to create it and start everything (it never replaces an existing .env)"; exit 1; }

dev: check-env ## Build and start db, redis, api, worker, analysis-worker, beat and web; wait until all are healthy
	$(COMPOSE) up --build --detach --wait --renew-anon-volumes || $(UP_HINT)
	@echo ""
	@echo "  Web:  http://localhost:5173  (or WEB_PORT from .env)"
	@echo "  API:  http://localhost:8000/api/v1/docs  (or API_PORT; readiness: /api/v1/health/ready)"
	@echo "  Logs: make logs    Stop: make down"
	@echo "  Ingestion: enable providers in .env (PROVIDER_<SLUG>_ENABLED=true); see make ingest"

dev-lan: check-env ## Like dev, but also lets phones and other devices on your Wi-Fi open the web app
	WEB_BIND_ADDRESS=0.0.0.0 $(COMPOSE) up --build --detach --wait --renew-anon-volumes || $(UP_HINT)
	@ip=$$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || hostname -I 2>/dev/null | awk '{print $$1}'); \
	ip=$${ip:-YOUR-WIFI-ADDRESS}; \
	port=$$(grep -E '^WEB_PORT=' .env 2>/dev/null | cut -d= -f2); port=$${port:-5173}; \
	echo ""; \
	echo "  On this computer:   http://localhost:$$port"; \
	echo "  On your phone:      http://$$ip:$$port  (same Wi-Fi network)"; \
	echo "  The web app is now reachable by anyone on this network. Back to local-only: make dev"; \
	echo "  Stop: make down"

down: ## Stop and remove containers (named data volumes are kept)
	$(COMPOSE) down

logs: ## Follow logs from all services
	$(COMPOSE) logs --follow

ps: ## Show service status and health
	$(COMPOSE) ps

migrate: check-env ## Apply database migrations (alembic upgrade head)
	$(COMPOSE) up --detach --wait db
	$(API_RUN) alembic upgrade head

test: test-api test-web test-mcp test-sdk test-plugins test-desktop ## Run backend (unit + integration), frontend, MCP server, SDK, plugin and desktop tests

test-api: migrate
	$(COMPOSE) up --detach --wait redis
	$(API_RUN) pytest

test-web: check-env
	$(WEB_RUN) pnpm test

test-mcp: check-env
	$(MCP_RUN) pytest

test-sdk: check-env
	$(SDK_PY_RUN) pytest
	$(SDK_TS_RUN) pnpm test

test-desktop: check-env ## Desktop app unit tests (apps/desktop; the Electron journey runs on a desktop, docs/desktop/README.md)
	$(DESKTOP_RUN) pnpm test

test-plugins: check-env ## Tests of a plugin in plugins/ (PLUGIN=multilingual-hazards)
	$(PLUGINS_RUN) pytest

coverage: migrate ## Tests with coverage reports in apps/api/coverage/ and apps/web/coverage/
	$(COMPOSE) up --detach --wait redis
	$(API_RUN) pytest --cov --cov-report=term --cov-report=xml --cov-report=html
	$(WEB_RUN) pnpm test:coverage

e2e: migrate ## Playwright journeys on a separate database seeded from recorded data (e2e/README.md)
	$(COMPOSE) up --detach --wait redis
	$(API_RUN) python -m tests.e2e_seed
	$(COMPOSE) --profile e2e run --rm e2e; status=$$?; \
	$(COMPOSE) --profile e2e rm --stop --force api-e2e web-e2e >/dev/null; exit $$status

lint: lint-api lint-web lint-mcp lint-sdk lint-plugins lint-desktop ## Lint, format-check and type-check backend, frontend, MCP server, SDKs, plugins and desktop app

lint-api: check-env
	$(API_RUN) sh -c "ruff check . && ruff format --check . && mypy"

lint-web: check-env
	$(WEB_RUN) sh -c "pnpm lint && pnpm format:check && pnpm typecheck"

lint-mcp: check-env
	$(MCP_RUN) sh -c "ruff check . && ruff format --check . && mypy"

lint-sdk: check-env
	$(SDK_PY_RUN) sh -c "ruff check . && ruff format --check . && mypy"
	$(SDK_TS_RUN) sh -c "pnpm format:check && pnpm typecheck"

lint-desktop: check-env
	$(DESKTOP_RUN) sh -c "pnpm lint && pnpm format:check && pnpm typecheck"

lint-plugins: check-env
	$(PLUGINS_RUN) sh -c "ruff check . && ruff format --check . && mypy"

format: format-api format-web format-mcp format-sdk format-plugins format-desktop ## Auto-format Python (Ruff) and TypeScript (Prettier) code

format-api: check-env
	$(API_RUN) sh -c "ruff check --fix . && ruff format ."

format-web: check-env
	$(WEB_RUN) pnpm format

format-mcp: check-env
	$(MCP_RUN) sh -c "ruff check --fix . && ruff format ."

format-sdk: check-env
	$(SDK_PY_RUN) sh -c "ruff check --fix . && ruff format ."
	$(SDK_TS_RUN) pnpm format

format-plugins: check-env
	$(PLUGINS_RUN) sh -c "ruff check --fix . && ruff format ."

format-desktop: check-env
	$(DESKTOP_RUN) pnpm format

# Pinned scanner versions for `make audit` (docs/security/audit-2026-12.md).
BANDIT := uvx --from bandit==1.9.4 bandit
PIP_AUDIT := uvx --from pip-audit==2.10.1 pip-audit --disable-pip --require-hashes --progress-spinner off -r /dev/stdin
UV_EXPORT := uv export --frozen --all-groups --no-emit-project -q
GITLEAKS_IMAGE := zricethezav/gitleaks:v8.30.1

audit: check-env ## Optional security scans: Bandit, pip-audit, pnpm audit, Gitleaks (needs internet)
	$(API_RUN) sh -c "$(BANDIT) -q -r src -ll && $(UV_EXPORT) | $(PIP_AUDIT)"
	$(MCP_RUN) sh -c "$(BANDIT) -q -r src -ll && $(UV_EXPORT) | $(PIP_AUDIT)"
	$(SDK_PY_RUN) sh -c "$(BANDIT) -q -r src -ll && $(UV_EXPORT) | $(PIP_AUDIT)"
	$(WEB_RUN) pnpm audit
	$(SDK_TS_RUN) pnpm audit
	docker run --rm -v "$(CURDIR):/repo:ro" $(GITLEAKS_IMAGE) git /repo --no-banner --redact

openapi: check-env ## Print the OpenAPI document (JSON) to stdout
	@$(API_RUN) python -m worldnexus.openapi

api-client: check-env ## Regenerate the web app's and SDKs' API types from the backend's OpenAPI document
	@$(API_RUN) python -m worldnexus.openapi > apps/web/src/lib/api/openapi.json
	cp apps/web/src/lib/api/openapi.json sdks/openapi.json
	$(WEB_RUN) pnpm generate:api
	$(SDK_TS_RUN) pnpm generate:api

ingest: migrate ## Ingest providers now: make ingest SOURCE=usgs-earthquakes (or SOURCE=--all, or ARGS=list)
	$(COMPOSE) up --detach --wait redis
	$(API_RUN) python -m worldnexus.ingest $(if $(ARGS),$(ARGS),run $(or $(SOURCE),--all))

analyze: migrate ## Run the intelligence pipeline now: make analyze (or ARGS=status, ARGS="retry --dead", ARGS=evaluate, ARGS=evaluate-multilingual)
	$(API_RUN) python -m worldnexus.analyze $(if $(ARGS),$(ARGS),run)

risk: ## Backtest the risk indicators: make risk (recorded USGS catalog; ARGS="evaluate --window-days 7", ARGS="evaluate --database")
	$(API_RUN) python -m worldnexus.risk $(if $(ARGS),$(ARGS),evaluate)

apikey: migrate ## Manage public API keys: make apikey ARGS="create my-app" (or ARGS=list, ARGS="revoke PREFIX")
	$(API_RUN) python -m worldnexus.apikeys $(if $(ARGS),$(ARGS),list)

test-live: check-env ## Optional: one real request to each provider (needs internet; spends quota)
	$(API_RUN) pytest tests/live --run-live

record-fixtures: check-env ## Optional: like test-live, and save the responses as recorded fixtures
	$(API_RUN) pytest tests/live --run-live --record-fixtures
