<div align="center">

# 🌍 WorldNexus

**Open-source global intelligence on a 3D globe. Every fact cited, nothing invented.**

Live world events, an AI analyst that shows its sources, a knowledge graph of
how events connect, what-if scenarios and history replay, all self-hosted with
one `./setup.sh`.

[![CI](https://github.com/siddartha-ai/world/actions/workflows/ci.yml/badge.svg)](https://github.com/siddartha-ai/world/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/siddartha-ai/world?include_prereleases)](https://github.com/siddartha-ai/world/releases)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
[![Python 3.13](https://img.shields.io/badge/python-3.13-3776AB?logo=python&logoColor=white)](apps/api)
[![TypeScript](https://img.shields.io/badge/TypeScript-strict-3178C6?logo=typescript&logoColor=white)](apps/web)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](apps/api)
[![PostGIS](https://img.shields.io/badge/PostgreSQL%20%2B%20PostGIS-4169E1?logo=postgresql&logoColor=white)](docs/architecture/database.md)
[![MCP server](https://img.shields.io/badge/MCP-server-7C3AED)](docs/api/mcp.md)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
[![GitHub stars](https://img.shields.io/github/stars/siddartha-ai/world?style=social)](https://github.com/siddartha-ai/world/stargazers)

[Quick start](#-quick-start) · [Features](#-features) · [Use it from code](#-use-it-from-code-and-ai-assistants) · [Architecture](docs/architecture/ARCHITECTURE.md) · [Roadmap](docs/roadmap.md) · [Contributing](CONTRIBUTING.md)

<img src="docs/assets/readme/overview.jpg" alt="WorldNexus Global Overview: a 3D Earth with event markers, the aurora, the space station's path and city weather, next to category counts, a timeline and a latest-events feed" width="100%">

<sub>The Global Overview running locally on real data from the sources listed [below](#-data-sources). Earth imagery: NASA (not live).</sub>

</div>

---

## Why WorldNexus?

Most "world monitor" dashboards either hide where their numbers come from or
let an AI make things up. WorldNexus is built the other way round:

- 🧾 **Every datum is attributable.** Source, link and fetch time travel with every record, all the way to the UI.
- 🚫 **No invented data.** If a source is not connected, the screen says so. Nothing is simulated or "filled in".
- 🤖 **AI that cites, or stays quiet.** The analyst answers only from stored records, quotes them, and says what it could not establish. It works without any model at all.
- 🧱 **Simple to run and change.** One modular monolith, one `docker compose`, strict types end to end, 44 architecture decision records explaining every choice.

## ✨ Features

<table>
<tr>
<td width="50%" valign="middle">

### 🌐 Global Overview
A realistic Earth with day and night, and glowing markers for what is
happening now: drag to spin it, click a marker for the event and its source.
The aurora forecast, the space station's path and city weather can be switched
on and off. Category and severity filters, a clickable timeline, saved
watchlists and a non-WebGL list view for accessibility.

</td>
<td width="50%"><img src="docs/assets/readme/globe.gif" alt="The WorldNexus globe turning once: day and night, event markers, the aurora forecast, the space station's path and city weather"></td>
</tr>
</table>

<table>
<tr>
<td width="50%" valign="top">

### 🤖 Grounded AI analyst
Ask "What is happening in Iran?" and get quoted passages with citations,
publication dates and limitations. Plug in a language model for written
summaries, or run it with none.

</td>
<td width="50%" valign="top">

### 🕸️ Global Impact Graph
How an event relates to countries, organizations, industries and other events.
Every edge says whether a source states it, a rule inferred it, or it is only
a hypothesis.

</td>
</tr>
<tr>
<td><img src="docs/assets/readme/ai-analyst.jpg" alt="AI analyst answering with quoted, cited passages"></td>
<td><img src="docs/assets/readme/impact-graph.jpg" alt="Impact Graph of a real blizzard warning, with direct and inferred links and the evidence behind one of them"></td>
</tr>
<tr>
<td width="50%" valign="top">

### 🧪 Scenario Lab
Transparent, deterministic what-if models (shipping disruption and more) with
best, base and worst cases and a sensitivity table. Always labelled
hypothetical, never a forecast.

</td>
<td width="50%" valign="top">

### ⏪ Historical Replay
Play back how events unfolded, with a density timeline that marks the periods
no source polled, globe playback, period comparison and CSV export.

</td>
</tr>
<tr>
<td><img src="docs/assets/readme/scenario-lab.jpg" alt="Scenario Lab shipping route disruption model"></td>
<td><img src="docs/assets/readme/historical-replay.jpg" alt="Historical Replay timeline with source coverage markers"></td>
</tr>
<tr>
<td width="50%" valign="top">

### 🔎 Event explorer
Full-text search with filters across every stored event, and detail pages
with evidence and related reports.

</td>
<td width="50%" valign="top">

### 🏳️ Country intelligence
Sourced country profiles built only from stored events: counts, lists and
timelines, each with its sources. Compare up to four side by side.

</td>
</tr>
<tr>
<td><img src="docs/assets/readme/explorer.jpg" alt="Live Intelligence event explorer"></td>
<td><img src="docs/assets/readme/countries.jpg" alt="Country Intelligence map of countries with events"></td>
</tr>
</table>

<table>
<tr>
<td width="50%" valign="middle">

### 📰 Topic pages
Geopolitics, Finance, Cyber, Climate & Disasters, Maritime, Infrastructure and
Technology. Each shows headlines from news outlets worldwide, linked to the
article and labelled with the word they were listed for, next to official
alerts and events where a source covers the topic.

</td>
<td width="50%"><img src="docs/assets/readme/cyber.jpg" alt="Cyber Intelligence page: news headlines beside known exploited vulnerabilities from CISA"></td>
</tr>
</table>

<sub>Every screenshot shows the app running on real data from its connected sources, taken on 24 December 2026. The Scenario Lab figures are model output, not data.</sub>

**Also inside:**

- 🧩 **Plugins** for new data providers, event classifiers and map layers, with declared permissions ([plugins](docs/plugins/README.md))
- 🌐 **Multilingual intelligence**: finds and matches reporting in other languages, with optional translation that never replaces the original text ([multilingual](docs/architecture/multilingual.md))
- 📈 **Risk indicators**: descriptive, evaluated comparisons of a country's recent record with its own past; not forecasts, no single score ([risk indicators](docs/architecture/risk-intelligence.md))
- 📱 **Mobile companion** at `/m`, a phone layout of its own ([mobile](docs/frontend/mobile.md))
- 🖥️ **Desktop app** for macOS, Windows and Linux that keeps your API key in the OS credential store ([desktop](docs/desktop/README.md))
- An intelligence pipeline (classification, entities, relationships, evidence passages), evidence and source verification, cross-category event correlation, enrichment and deduplication
- A public REST API with an event stream, API keys and rate limits, and a production deployment with automatic HTTPS and Prometheus metrics

## 🚀 Quick start

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/)
   and start it. On Windows, also install [WSL](https://learn.microsoft.com/windows/wsl/install)
   and use its Ubuntu terminal for the next step.
2. Paste this into a terminal:

```bash
git clone https://github.com/siddartha-ai/world.git worldnexus && cd worldnexus && ./setup.sh
```

The first run takes several minutes. When it finishes, it prints the address to
open, normally **http://localhost:5173**, and the globe fills up with real events.

`setup.sh` writes your settings to `.env` with a random database password, picks
free ports, turns on the data sources that need no key, and builds and starts
everything in Docker. Open-Meteo's free weather data is for non-commercial use
only. Use `./setup.sh --no-data` to leave every source off. It never changes an
existing `.env`, so run it again whenever you want to start WorldNexus or after
`git pull`. To stop: `docker compose down` (your data is kept).

Manual steps, ports and troubleshooting: [docs/development.md](docs/development.md).

## 🧑‍💻 Use it from code and AI assistants

**Command line**

```bash
pip install ./sdks/python
worldnexus events search flood --country IN --since 7d
worldnexus earthquakes --min-magnitude 5 --since 24h
```

**Python**

```python
from worldnexus_sdk import WorldNexus

with WorldNexus("http://localhost:8000") as client:
    for event in client.events.search("earthquake", countries=["JP"]).items:
        print(event.title, event.severity.level)
```

**AI assistants (MCP).** A read-only [MCP server](docs/api/mcp.md) lets Claude
and other MCP clients query your WorldNexus instance, with source attribution
on every result.

A TypeScript SDK, the [public REST API](docs/api/public-api.md) and a
server-sent event stream are documented in [docs/api](docs/api/sdks.md).

## 📡 Data sources

| Source | What it adds | Notes |
|---|---|---|
| [GDELT 2.0 Event Database](docs/data-sources/gdelt-events.md) | Machine-coded world events from news coverage | No key, every 15 minutes |
| [USGS earthquakes](docs/data-sources/usgs-earthquakes.md) | Real-time earthquakes | No key |
| [Open-Meteo](docs/data-sources/open-meteo.md) | Weather forecasts | No key, non-commercial use |
| [CISA Known Exploited Vulnerabilities](docs/data-sources/cisa-kev.md) | Vulnerabilities known to be exploited | No key, public domain |
| [GDACS](docs/data-sources/gdacs-alerts.md) | Cyclones, floods, droughts, forest fires and volcanoes worldwide | No key |
| [US National Weather Service](docs/data-sources/nws-alerts.md) | Extreme weather warnings in the United States | No key, public domain |
| [National Vulnerability Database](docs/data-sources/nvd-cves.md) | New critical vulnerabilities | No key, public domain |
| [GDELT news headlines](docs/data-sources/gdelt-articles.md) | Headlines by topic for the Geopolitics, Finance, Cyber, Climate, Maritime, Infrastructure and Technology pages | No key, every 15 minutes |
| [NOAA aurora forecast](docs/data-sources/noaa-aurora.md) | The aurora on the globe | No key |
| [NASA](docs/data-sources/nasa-iss.md) | The space station and its path on the globe | No key |
| [Open-Meteo current](docs/data-sources/open-meteo-current.md) | Weather in large cities on the globe | No key, non-commercial use |

Every source is documented (license, terms, attribution, rate limits) before
its connector merges. Want another one? See
[adding a provider](docs/providers.md) and the
[data source policy](docs/data-sources/README.md).

## 🏗️ Tech stack

| Area | Choice |
|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS, shadcn/ui |
| Globe | globe.gl on Three.js |
| Backend | Python 3.13, FastAPI, Pydantic v2 |
| Data | PostgreSQL 18 + PostGIS (3.6 locally, see ADR-0015), SQLAlchemy 2, Alembic |
| Background work | Celery + Redis |
| Testing | Pytest, Vitest, Playwright |
| Deployment | Docker Compose, Caddy (automatic HTTPS), Prometheus metrics |

Why each was chosen: [docs/decisions](docs/decisions/README.md).

```
apps/api/      Python backend (FastAPI + Celery), package `worldnexus`
apps/web/      React + TypeScript frontend
apps/mcp/      Read-only MCP server
apps/desktop/  Desktop app (Electron) for macOS, Windows and Linux
sdks/          Python and TypeScript SDKs, `worldnexus` CLI
e2e/           Playwright end-to-end journeys
docs/          Architecture, ADRs, roadmap, data-source notes
infra/         Dockerfiles, Caddyfile and database init scripts
scripts/       Operator scripts (backup, restore)
```

<details>
<summary><b>All <code>make</code> commands</b></summary>

| Command | What it does |
|---|---|
| `./setup.sh` | Set up and start everything; safe to run again ([quick start](#-quick-start)) |
| `make dev` | Build and start all services |
| `make dev-lan` | Same as `make dev`, and lets phones on your Wi-Fi open the web app ([how](docs/development.md#opening-the-app-from-a-phone-on-the-same-wi-fi)) |
| `make test` | Backend (Pytest, real PostGIS + Redis), frontend (Vitest), MCP server and SDK tests |
| `make lint` | Ruff, mypy strict, ESLint, Prettier check, `tsc` |
| `make format` | Ruff and Prettier auto-format |
| `make migrate` | Apply Alembic migrations |
| `make api-client` | Regenerate the web app's and SDKs' API types after an API change |
| `make ingest SOURCE=<slug>` | Ingest an enabled provider now (`SOURCE=--all`, `ARGS=list`, `ARGS=enrich` to enrich older events) |
| `make analyze` | Run the intelligence pipeline now (`ARGS=status`, `ARGS=backfill`, `ARGS="retry --dead"`, `ARGS=evaluate`, `ARGS=correlations`) |
| `make apikey` | Manage public API keys (`ARGS="create NAME"`, `ARGS=list`, `ARGS="revoke PREFIX"`) |
| `make risk` | Evaluate the risk indicator method on the recorded USGS catalogue (`ARGS="evaluate --window-days 7\|30\|90"`) |
| `make test-mcp` / `make lint-mcp` | Test / lint the MCP server in `apps/mcp` (both also run in `make test` / `make lint`) |
| `make test-sdk` / `make lint-sdk` | Test / lint the Python and TypeScript SDKs and the CLI in `sdks/` (both also run in `make test` / `make lint`) |
| `make test-desktop` / `make lint-desktop` | Test / lint the desktop app in `apps/desktop` ([docs/desktop](docs/desktop/README.md); both also run in `make test` / `make lint`) |
| `make audit` | Optional security scans: Bandit, pip-audit, pnpm audit, Gitleaks (needs internet; [audit report](docs/security/audit-2026-12.md)) |
| `make coverage` | Backend and frontend tests with coverage reports in `apps/api/coverage/` and `apps/web/coverage/` |
| `make e2e` | Playwright end-to-end journeys on a separate database seeded from recorded data ([testing.md](docs/testing.md)) |
| `make down` | Stop containers (data volumes are kept) |

</details>

### Deploying

`docker-compose.prod.yml` runs WorldNexus on one server with automatic HTTPS
(Caddy), non-root containers, separate database roles and Prometheus metrics.
Guides for a VPS and for managed hosting, plus backups, restore and rollback:
[docs/deployment](docs/deployment/README.md).

## 🗺️ Project status

**Phase 1 (walking skeleton) is done; Phase 2 (events core) is in progress.** Everything shown above runs
today. The domain pages (finance, cyber, maritime and others) show headlines and
events; market prices, ship positions and outage feeds come in later phases, each
with its own documented data sources. See the [roadmap](docs/roadmap.md) for what is done and what is next.

Deep dives: [canonical events](docs/architecture/canonical-events.md) ·
[ingestion and providers](docs/providers.md) ·
[enrichment](docs/architecture/enrichment.md) ·
[intelligence pipeline](docs/architecture/intelligence-pipeline.md) ·
[extraction evaluation](docs/architecture/extraction-evaluation.md) ·
[AI analyst](docs/architecture/ai-analyst.md) ·
[evidence verification](docs/architecture/evidence-verification.md) ·
[event correlation](docs/architecture/event-correlation.md) ·
[country profiles](docs/architecture/country-profiles.md) ·
[impact graph](docs/architecture/impact-graph.md) ·
[scenario lab](docs/architecture/scenario-lab.md) ·
[historical replay](docs/architecture/historical-replay.md) ·
[design system](docs/frontend/design-system.md) ·
[testing](docs/testing.md) ·
[engineering instructions (CLAUDE.md)](CLAUDE.md)

New here? Start at the [documentation index](docs/README.md), the
[v0.1.0 release notes](docs/releases/v0.1.0.md) and the [changelog](CHANGELOG.md).

## 🤝 Contributing

Contributions of every size are welcome: a new data source or
[plugin](docs/plugins/contributor-guide.md), a bug fix, a translation of the
docs or a better screenshot. Start with
[CONTRIBUTING.md](CONTRIBUTING.md), look for issues labelled
[`good first issue`](https://github.com/siddartha-ai/world/labels/good%20first%20issue),
read the [community guide](docs/community/README.md) for where to ask
questions, and follow the [Code of Conduct](CODE_OF_CONDUCT.md). To report a
vulnerability, see [SECURITY.md](SECURITY.md) rather than opening a public
issue.

**If WorldNexus is useful or interesting to you, a ⭐ on GitHub helps other
people find it.**

## 📄 License

WorldNexus code is licensed under the [Apache License 2.0](LICENSE). Data
retrieved from third-party sources remains subject to each source's own terms,
documented in [docs/data-sources](docs/data-sources/README.md).
