# WorldNexus developer commands. Everything runs inside docker compose, so the
# only host requirements are Docker (with Compose v2) and make.
# Run `make help` for the list.

COMPOSE ?= docker compose
API_RUN := $(COMPOSE) run --rm --no-deps api
WEB_RUN := $(COMPOSE) run --rm --no-deps web
MCP_RUN := $(COMPOSE) run --rm --no-deps --user root mcp

.DEFAULT_GOAL := help
.PHONY: help dev down logs ps migrate test test-api test-web test-mcp lint lint-api lint-web lint-mcp \
	format format-api format-web format-mcp openapi api-client check-env ingest analyze apikey test-live record-fixtures

help: ## Show available commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  %-10s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

check-env:
	@test -f .env || { echo "Missing .env. Run: cp .env.example .env  (then set your own local password)"; exit 1; }

dev: check-env ## Build and start db, redis, api, worker, analysis-worker, beat and web; wait until all are healthy
	$(COMPOSE) up --build --detach --wait --renew-anon-volumes
	@echo ""
	@echo "  Web:  http://localhost:5173  (or WEB_PORT from .env)"
	@echo "  API:  http://localhost:8000/api/v1/docs  (or API_PORT; readiness: /api/v1/health/ready)"
	@echo "  Logs: make logs    Stop: make down"
	@echo "  Ingestion: enable providers in .env (PROVIDER_<SLUG>_ENABLED=true); see make ingest"

down: ## Stop and remove containers (named data volumes are kept)
	$(COMPOSE) down

logs: ## Follow logs from all services
	$(COMPOSE) logs --follow

ps: ## Show service status and health
	$(COMPOSE) ps

migrate: check-env ## Apply database migrations (alembic upgrade head)
	$(COMPOSE) up --detach --wait db
	$(API_RUN) alembic upgrade head

test: test-api test-web test-mcp ## Run backend (unit + integration), frontend and MCP server tests

test-api: migrate
	$(COMPOSE) up --detach --wait redis
	$(API_RUN) pytest

test-web: check-env
	$(WEB_RUN) pnpm test

test-mcp: check-env
	$(MCP_RUN) pytest

lint: lint-api lint-web lint-mcp ## Lint, format-check and type-check backend, frontend and MCP server

lint-api: check-env
	$(API_RUN) sh -c "ruff check . && ruff format --check . && mypy"

lint-web: check-env
	$(WEB_RUN) sh -c "pnpm lint && pnpm format:check && pnpm typecheck"

lint-mcp: check-env
	$(MCP_RUN) sh -c "ruff check . && ruff format --check . && mypy"

format: format-api format-web format-mcp ## Auto-format backend and MCP server (Ruff) and frontend (Prettier)

format-api: check-env
	$(API_RUN) sh -c "ruff check --fix . && ruff format ."

format-web: check-env
	$(WEB_RUN) pnpm format

format-mcp: check-env
	$(MCP_RUN) sh -c "ruff check --fix . && ruff format ."

openapi: check-env ## Print the OpenAPI document (JSON) to stdout
	@$(API_RUN) python -m worldnexus.openapi

api-client: check-env ## Regenerate the web app's API types from the backend's OpenAPI document
	@$(API_RUN) python -m worldnexus.openapi > apps/web/src/lib/api/openapi.json
	$(WEB_RUN) pnpm generate:api

ingest: migrate ## Ingest providers now: make ingest SOURCE=usgs-earthquakes (or SOURCE=--all, or ARGS=list)
	$(COMPOSE) up --detach --wait redis
	$(API_RUN) python -m worldnexus.ingest $(if $(ARGS),$(ARGS),run $(or $(SOURCE),--all))

analyze: migrate ## Run the intelligence pipeline now: make analyze (or ARGS=status, ARGS="retry --dead", ARGS=evaluate)
	$(API_RUN) python -m worldnexus.analyze $(if $(ARGS),$(ARGS),run)

apikey: migrate ## Manage public API keys: make apikey ARGS="create my-app" (or ARGS=list, ARGS="revoke PREFIX")
	$(API_RUN) python -m worldnexus.apikeys $(if $(ARGS),$(ARGS),list)

test-live: check-env ## Optional: one real request to each provider (needs internet; spends quota)
	$(API_RUN) pytest tests/live --run-live

record-fixtures: check-env ## Optional: like test-live, and save the responses as recorded fixtures
	$(API_RUN) pytest tests/live --run-live --record-fixtures
