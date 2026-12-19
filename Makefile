# WorldNexus developer commands. Everything runs inside docker compose, so the
# only host requirements are Docker (with Compose v2) and make.
# Run `make help` for the list.

COMPOSE ?= docker compose
API_RUN := $(COMPOSE) run --rm --no-deps api
WEB_RUN := $(COMPOSE) run --rm --no-deps web

.DEFAULT_GOAL := help
.PHONY: help dev dev-lan down logs ps migrate test test-api test-web lint lint-api lint-web \
	format format-api format-web openapi api-client check-env ingest analyze test-live record-fixtures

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

dev-lan: check-env ## Like dev, but also lets phones and other devices on your Wi-Fi open the web app
	WEB_BIND_ADDRESS=0.0.0.0 $(COMPOSE) up --build --detach --wait --renew-anon-volumes
	@ip=$$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || hostname -I 2>/dev/null | awk '{print $$1}'); \
	port=$$(grep -E '^WEB_PORT=' .env 2>/dev/null | cut -d= -f2); port=$${port:-5173}; \
	echo ""; \
	echo "  On this computer:   http://localhost:$$port"; \
	echo "  On your phone:      http://$${ip:-<this computer's Wi-Fi IP>}:$$port  (same Wi-Fi network)"; \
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

test: test-api test-web ## Run backend (unit + integration) and frontend tests

test-api: migrate
	$(COMPOSE) up --detach --wait redis
	$(API_RUN) pytest

test-web: check-env
	$(WEB_RUN) pnpm test

lint: lint-api lint-web ## Lint, format-check and type-check backend and frontend

lint-api: check-env
	$(API_RUN) sh -c "ruff check . && ruff format --check . && mypy"

lint-web: check-env
	$(WEB_RUN) sh -c "pnpm lint && pnpm format:check && pnpm typecheck"

format: format-api format-web ## Auto-format backend (Ruff) and frontend (Prettier)

format-api: check-env
	$(API_RUN) sh -c "ruff check --fix . && ruff format ."

format-web: check-env
	$(WEB_RUN) pnpm format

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

test-live: check-env ## Optional: one real request to each provider (needs internet; spends quota)
	$(API_RUN) pytest tests/live --run-live

record-fixtures: check-env ## Optional: like test-live, and save the responses as recorded fixtures
	$(API_RUN) pytest tests/live --run-live --record-fixtures
