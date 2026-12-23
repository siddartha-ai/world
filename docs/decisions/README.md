# Architecture Decision Records

This directory records significant architectural decisions, why they were made,
and what was rejected. Process: [ADR-0001](0001-record-architecture-decisions.md).
Template: [0000-template.md](0000-template.md).

| ADR | Title | Status |
|---|---|---|
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions | Accepted |
| [0002](0002-modular-monolith.md) | Use a modular monolith | Accepted (spine amended by 0017) |
| [0003](0003-monorepo-layout.md) | Monorepo with apps/ layout | Accepted |
| [0004](0004-backend-stack.md) | Backend: Python, FastAPI, SQLAlchemy 2, Alembic, psycopg 3 | Accepted |
| [0005](0005-postgresql-postgis.md) | PostgreSQL with PostGIS as the system of record | Accepted (location type amended by 0017) |
| [0006](0006-redis-celery.md) | Redis and Celery for background work | Accepted (sync engine in tasks superseded by 0020) |
| [0007](0007-frontend-stack.md) | Frontend: React, TypeScript, Vite, Tailwind, shadcn/ui, globe.gl | Accepted |
| [0008](0008-api-design.md) | REST API conventions | Accepted (health paths amended by 0016) |
| [0009](0009-testing-strategy.md) | Testing strategy: Pytest, Vitest, Playwright | Accepted |
| [0010](0010-data-provenance.md) | Data provenance and the no-fabricated-data rule | Accepted |
| [0011](0011-configuration-and-secrets.md) | Configuration and secrets via environment | Accepted |
| [0012](0012-apache-2-license.md) | License under Apache-2.0 | Accepted |
| [0013](0013-developer-tooling.md) | Developer tooling: uv, pnpm, Ruff, mypy, ESLint, Prettier | Accepted |
| [0014](0014-ai-analysis-boundary.md) | AI analysis behind a provider-neutral interface | Proposed (provider interface and rule output amended by 0024; question answering by 0026) |
| [0015](0015-local-dev-environment.md) | Containerized local development on multi-arch images | Accepted |
| [0016](0016-api-foundation-conventions.md) | API foundation: responses, errors, request IDs, logging, DI | Accepted |
| [0017](0017-initial-domain-schema.md) | Initial domain schema | Accepted (taxonomy seeding amended by 0018) |
| [0018](0018-canonical-event-format.md) | Canonical event format | Accepted |
| [0019](0019-provider-framework.md) | External data provider framework | Accepted |
| [0020](0020-ingestion-pipeline.md) | Ingestion pipeline and the first three providers | Accepted |
| [0021](0021-enrichment-and-deduplication.md) | Event enrichment and deterministic deduplication | Accepted |
| [0022](0022-frontend-design-system.md) | Frontend design system and its dependencies | Accepted |
| [0023](0023-routing-server-state-and-app-shell.md) | Routing, server state, API client and the application shell | Accepted |
| [0024](0024-intelligence-processing-pipeline.md) | Intelligence processing pipeline | Accepted |
| [0029](0029-globe-rendering-and-events-read-api.md) | Globe rendering and the events read API | Accepted |
| [0025](0025-ai-assisted-extraction.md) | AI-assisted classification and entity extraction | Accepted |
| [0026](0026-grounded-ai-analyst.md) | Grounded AI Intelligence Analyst | Accepted |
| [0027](0027-evidence-and-source-verification.md) | Evidence and source verification engine | Accepted |
| [0028](0028-event-correlation-and-knowledge-graph.md) | Event correlation and knowledge graph | Accepted |
| [0030](0030-country-intelligence-profiles.md) | Country intelligence profiles | Accepted |
| [0031](0031-global-impact-graph.md) | Global Impact Graph | Accepted |
| [0032](0032-scenario-lab.md) | Scenario Lab with deterministic, versioned models | Accepted |
| [0033](0033-historical-replay.md) | Historical event replay from stored events | Accepted |
| [0034](0034-public-rest-api.md) | Public REST API: feeds, event stream, API keys and usage limits | Accepted |
| [0035](0035-mcp-server.md) | Read-only MCP server over the public API | Accepted |
| [0036](0036-cli-and-sdks.md) | Python and TypeScript SDKs and the `worldnexus` CLI | Accepted |
| [0037](0037-production-deployment-and-observability.md) | Production deployment, observability and performance baseline | Accepted |
| [0038](0038-plugin-system.md) | Plugin system for providers, classifiers and map layers | Accepted |
| [0039](0039-multilingual-intelligence.md) | Multilingual event intelligence | Accepted |
| [0040](0040-mobile-companion.md) | Mobile companion experience | Accepted |
| [0041](0041-risk-indicators.md) | Transparent risk indicators | Accepted |
| [0042](0042-desktop-application.md) | Desktop application with Electron | Accepted |
| [0043](0043-live-layers.md) | Live layers on the globe: aurora, space station, city weather | Accepted |
| [0044](0044-news-headlines-and-domain-pages.md) | News headlines and the seven domain pages | Accepted |

To add a decision: copy the template to the next number, fill it in, add a
row here, and include it in the pull request that implements it.
