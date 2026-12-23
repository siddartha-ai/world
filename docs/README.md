# WorldNexus documentation

Start with the [README](../README.md) for what WorldNexus is and a quick
start. Everything else is here, rendered by GitHub. (A separate documentation
website is not built yet; these pages are the source it would use.)

## Architecture at a glance

```mermaid
flowchart LR
    subgraph sources["Public data sources"]
        gdelt["GDELT 2.0 events"]
        usgs["USGS earthquakes"]
        meteo["Open-Meteo forecasts"]
        live["Live layers: NOAA aurora,<br/>NASA station path, city weather"]
    end

    subgraph backend["WorldNexus backend (one Python package)"]
        beat["beat<br/>schedules polls"]
        worker["worker<br/>ingest, enrich, deduplicate"]
        analysis["analysis-worker<br/>classify, extract, verify, correlate"]
        api["api<br/>FastAPI /api/v1"]
    end

    db[("PostgreSQL + PostGIS<br/>system of record")]
    redis[("Redis<br/>broker, limits, health")]
    llm["Language model<br/>(optional)"]

    web["Web app<br/>React + 3D globe"]
    clients["SDKs, CLI,<br/>MCP server"]

    beat -->|tasks| redis
    redis --> worker
    redis --> analysis
    sources -->|HTTPS, allowlisted| worker
    worker --> db
    analysis --> db
    analysis -.->|cited passages only| llm
    api --> db
    api --> redis
    web -->|/api/v1| api
    clients -->|/api/v1| api
```

Every arrow into the database carries source attribution; the web app and
clients never call third-party sources directly. Details:
[ARCHITECTURE.md](architecture/ARCHITECTURE.md) and the
[decision records](decisions/README.md).

## Using WorldNexus

| Guide | |
|---|---|
| [Local development](development.md) | Install, first run, ingesting data, commands |
| [Configuration](configuration.md) | Which settings to change and why |
| [Troubleshooting](troubleshooting.md) | Common problems and fixes |
| [Data sources](data-sources/README.md) | Each source's license, terms, attribution and limits |
| [Deployment](deployment/README.md) | Production on a VPS or managed hosting, operations, monitoring |

## APIs and integrations

| Guide | |
|---|---|
| [Public REST API](api/public-api.md) | Endpoints, rate limits, API keys, event stream, versioning. Interactive docs at `/api/v1/docs` on a running instance |
| [SDKs and CLI](api/sdks.md) | Python and TypeScript SDKs, the `worldnexus` command |
| [MCP server](api/mcp.md) | Read-only access for AI assistants |
| [Plugins](plugins/README.md) and [writing one](plugins/contributor-guide.md) | Community providers, classifiers and map layers |

## How it works

| Topic | |
|---|---|
| [Canonical events](architecture/canonical-events.md) | The event format every source is normalised to |
| [Providers](providers.md) | The provider framework and how to add a source |
| [Database](architecture/database.md) | Schema and conventions |
| [Enrichment](architecture/enrichment.md) | Geocoding, countries, deduplication |
| [Intelligence pipeline](architecture/intelligence-pipeline.md) | Classification, entities, evidence, summaries |
| [Extraction evaluation](architecture/extraction-evaluation.md) | How extraction quality is measured |
| [Multilingual intelligence](architecture/multilingual.md) | Language identification, country names in other languages, labelled translations |
| [AI analyst](architecture/ai-analyst.md) | Grounded answers with citations |
| [Evidence verification](architecture/evidence-verification.md) | Claims, corroboration, labels |
| [Event correlation](architecture/event-correlation.md) | Relationships between events |
| [Briefings](architecture/briefings.md) | Notable events of a period, how they are chosen |
| [Country profiles](architecture/country-profiles.md) | Sourced country intelligence |
| [Impact graph](architecture/impact-graph.md) | Events, countries, organizations and industries |
| [Scenario Lab](architecture/scenario-lab.md) | Deterministic what-if models |
| [Risk indicators](architecture/risk-intelligence.md) | Descriptive indicators, method, limitations and evaluation |
| [Historical replay](architecture/historical-replay.md) | Timeline, coverage and export |
| [Design system](frontend/design-system.md), [globe](frontend/globe.md), [dashboard](frontend/dashboard.md), [explorer](frontend/explorer.md), [mobile companion](frontend/mobile.md) | Frontend |
| [Desktop app](desktop/README.md) | Electron client: settings, keychain, notifications, packaging and releases |

## Project

| | |
|---|---|
| [Roadmap](roadmap.md) | What is done, what is next, what is not built yet |
| [Changelog](../CHANGELOG.md) | What changed in each version |
| [v0.1.0 release notes](releases/v0.1.0.md) and [readiness report](releases/v0.1.0-readiness.md) | The first release and how it was verified |
| [Testing](testing.md) | Test suites, journeys, coverage |
| [Security audit](security/audit-2026-12.md) and [SECURITY.md](../SECURITY.md) | Findings and how to report vulnerabilities |
| [Contributing](../CONTRIBUTING.md) and [community](community/README.md) | How to help, where to ask, good first issues |
| [CLAUDE.md](../CLAUDE.md) | Engineering rules for every contributor, human or AI |
