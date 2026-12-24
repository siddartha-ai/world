# Changelog

All notable changes to WorldNexus are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/). Until 1.0, minor versions may
change the API; breaking changes are listed under **Changed** with a migration
note.

## [Unreleased]

### Added

- **Upcoming events**: the mobile feed has an "Upcoming" list of forecasts and
  announced warnings, soonest first, and Live Intelligence has "Include upcoming".
- The Country Intelligence map draws the world's land behind its dots.
- Open-Meteo places can carry a country code
  (`PROVIDER_OPEN_METEO_LOCATIONS=Sydney|-33.8688|151.2093|AU`); the default cities
  do, so their forecasts now belong to a country.
- **Earthquake details in plain words**: an earthquake's page and side panel show
  its depth, felt reports, shaking, USGS's estimate of the harm, the tsunami flag,
  whether a person reviewed it and the nearest city, and say why a value is
  missing. `GET /api/v1/events/{id}` has them as `earthquake`, with the new `cdi`
  (strongest shaking people reported) also in `GET /api/v1/earthquakes`. Works for
  events already stored.
- **Seven new pages**: Geopolitics, Finance, Cyber Intelligence, Climate &
  Disasters, Maritime & Trade, Infrastructure and Technology replace their
  "Soon" placeholders with headlines linked to their outlets, event feeds, the
  countries mentioned most and the state of each source
  ([domains.md](docs/frontend/domains.md), ADR-0044).
- **News headlines** by topic from GDELT's Global Knowledge Graph
  (`PROVIDER_GDELT_ARTICLES_ENABLED`, `GET /api/v1/headlines` and
  `/headlines/stats`). Each says which word and theme it is listed for. Run
  `make migrate`: this adds migration `0015`.
- **CISA Known Exploited Vulnerabilities** as cybersecurity events
  (`PROVIDER_CISA_KEV_ENABLED`).
- **Official alerts**: disasters worldwide from GDACS
  (`PROVIDER_GDACS_ALERTS_ENABLED`), extreme weather warnings from the US National
  Weather Service (`PROVIDER_NWS_ALERTS_ENABLED`) and new critical vulnerabilities
  from the National Vulnerability Database (`PROVIDER_NVD_CVES_ENABLED`). None needs
  a key.
- **One-command setup**: `./setup.sh` creates `.env` with a random database
  password and free ports, turns on the data sources that need no key
  (`--no-data` leaves them off), builds, migrates, starts everything and fetches
  the first events. It never changes an existing `.env`.
- **News headlines on events**: events coded by GDELT carry their source
  article's headline and publisher (`article` in `GET /api/v1/events` and
  `/events/{id}`, read from GDELT's Global Knowledge Graph;
  `PROVIDER_GDELT_EVENTS_HEADLINES=false` turns it off). The web app leads with
  the headline and a link to the article, and GDELT event descriptions are in
  plain words instead of CAMEO codes. Events whose source gives only the day
  (`occurred_on_day_only`) no longer show a time of day.
- **News videos on events**: events coded by GDELT link the videos embedded in
  their source article (`article_videos` in `GET /api/v1/events/{id}`, read from
  GDELT's Global Knowledge Graph; `PROVIDER_GDELT_EVENTS_VIDEO_LINKS=false`
  turns it off and saves 3 to 6 MB every 15 minutes), and every event offers
  Google Videos and YouTube searches, labelled as unchecked.
- **Plugins**: community data providers, classifiers and map layers, loaded
  only when listed in `PLUGINS_ENABLED`, with manifests, plugin API version
  checks, declared permissions, per-plugin settings, error isolation,
  `GET /api/v1/plugins`, a testing kit, an example plugin
  (`plugins/multilingual-hazards`) and a contributor guide
  ([docs/plugins](docs/plugins/README.md), ADR-0038). Plugin map layers appear
  on the Global Overview.
- **Multilingual intelligence** (ADR-0039,
  [multilingual.md](docs/architecture/multilingual.md)): optional GDELT
  Translingual events with their source language
  (`PROVIDER_GDELT_EVENTS_TRANSLINGUAL`); language identification for stored
  text; country names matched in Spanish, French, German, Portuguese, Italian
  and Indonesian; optional English machine translations
  (`ANALYSIS_LLM_TRANSLATE`) stored apart from the original in
  `analysis_translation` (migration 0014) and labelled in the evidence panel;
  `records` in `GET /api/v1/analysis/events/{id}/evidence` and
  `original_language` in `GET /api/v1/events/{id}`;
  `make analyze ARGS=evaluate-multilingual`.

- **Mobile companion** at `/m` (ADR-0040,
  [mobile.md](docs/frontend/mobile.md)): a phone layout with a bottom tab
  bar, an event feed, event details, a simplified SVG globe (no WebGL),
  country intelligence, saved watchlists shared with the desktop overview,
  watchlist alerts with optional device notifications, and search. The
  desktop shell offers it on phone-width screens. `d3-geo` is now a direct
  web dependency.

- **Desktop app** (`apps/desktop`, ADR-0042,
  [docs/desktop](docs/desktop/README.md)): an Electron client for macOS,
  Windows and Linux around the same web app, connected to a server you set;
  API key in the OS credential store and never exposed to pages; native
  notifications for watchlist alerts; daily update notices; Desktop settings
  page at `/desktop`; packaging with electron-builder; `make test-desktop`,
  `make lint-desktop`, `make format-desktop`.

- **Risk indicators** (ADR-0041,
  [risk-intelligence.md](docs/architecture/risk-intelligence.md)):
  descriptive, per country and category: activity against a usual range from
  the previous eight windows (only windows with enough source coverage),
  severity mix with an interval, and concentration; no combined score and no
  forecast; dependencies reported unavailable. `GET /api/v1/risk/countries/{code}`,
  `GET /api/v1/risk/overview`, cards on the country pages and the countries
  page, and `make risk` to evaluate the method on the recorded USGS M5.5+
  catalogue (2016–2025).

### Changed

- "Latest events" lists only what has happened; forecasts stay in the weather feed.
  Events that GDELT coded from one article share a row in the feeds ("+4 more events
  from this article").
- When the API's request limit is reached, pages wait as long as it asks and load
  by themselves instead of showing errors.
- Browser tabs are named after the event or country they show.
- Saved watchlists now update everywhere they are shown at once (and across
  tabs) when one is added or removed.
- The analysis classification stage is now version `k3` (it records plugin
  suggestions), normalization `n2` (BCP 47 language tags, `und` when unknown)
  and the entity rules `r3`, and a `translation` stage (`z1`) was added, so
  stored records are analysed again once after upgrading. Run
  `make migrate` for migration 0014.
- **Intelligence briefings**: `GET /api/v1/analysis/briefing` and the Global
  Overview's briefing panel list the notable events of the period with their
  stored summaries and sources, and say how they were chosen
  ([briefings](docs/architecture/briefings.md)).
- **Briefing tools** for plugins (plugin API 1.1, permission
  `analyze_events`): findings about a briefing's events, shown with the plugin
  that made them. Plugins built for 1.0 still load.
- CI runs the Playwright journeys and, in a separate workflow that also runs
  weekly, the security scans of `make audit`.
- `make dev-lan` starts the development stack with the web app reachable from
  phones on the same Wi-Fi ([development.md](docs/development.md)).
- `GET /api/v1/events` accepts `first_seen_after`: events first stored after a
  time, whenever they occurred.

### Fixed

- "Unusual activity" no longer reports large false spikes during the first hour after
  a source is turned on.
- Event tables give the event the most room, Impact Graph lines stop at the boxes
  instead of crossing their text, the globe's key no longer covers much of the globe
  or the selected event's card, and the icon sidebar's links are styled as intended.
- Quotes and dashes that GDELT sends wrongly encoded are repaired in names and headlines.
- **Source coverage after downtime.** An ingestion run after a gap recorded the
  whole gap as polled although the source reached back only part of it, and
  every source's first run recorded no period at all, so the replay timeline
  never showed `not_covered` and risk indicators could read an outage as unusually
  low activity. Runs now record the period the source's answer covered. Runs
  recorded before the upgrade keep the period they claimed.
- **Watchlist alerts** (mobile and desktop) counted events by when they
  occurred. GDELT dates events 00:00 UTC of their day, so after a list was
  opened the rest of that day's reports never alerted, and forecasts stayed
  "new" however often the list was opened. Alerts now count events by when
  they arrived.
- **Saving a watchlist** failed silently when the app was opened over plain HTTP
  at anything but `localhost`, such as a phone using `make dev-lan`. "Copy link"
  now says there that it cannot copy, and the alerts page says why
  notifications are off.
- **`make dev-lan` on macOS** started everything, then failed with a shell
  syntax error instead of printing the phone's link. `make dev` and
  `make dev-lan` also say what to do when a port is taken, and the setup steps
  use `cp -n`, which keeps an existing `.env`.
- **Notification taps** did nothing when the open page was the mobile feed or
  a desktop page; they now open the alerts.
- Bulgarian, Belarusian, Kyrgyz, Macedonian and Mongolian text was labelled
  Russian or Ukrainian; it is now `und-Cyrl` (normalization `n3`, so stored
  records are analysed again once).
- Statement extraction took quadratic time on long runs of capital letters in
  source text (WN-SEC-01 follow-up).
- Control characters U+0080–U+009F in source text are removed from event
  titles, descriptions and place names. Events stored earlier change when their
  source next updates them.
- Watchlists and other values saved in the browser were lost at once when
  browser storage was full; they now last for the visit.

## [0.1.0] - 2026-12-20

The first release. Release notes: [docs/releases/v0.1.0.md](docs/releases/v0.1.0.md);
verification: [readiness report](docs/releases/v0.1.0-readiness.md).

### Added

- **Global Overview**: a 3D globe of stored events with category, severity,
  region and time filters, a clickable timeline, stat tiles, saved watchlists
  (in the browser) and a list view that works without WebGL.
- **Event explorer** (`/live`): search and filters over every stored event,
  and event pages with locations, evidence, sources and related events.
- **Ingestion** from three documented public sources, all off by default:
  GDELT 2.0 Event Database, USGS earthquake feeds and Open-Meteo forecasts.
  Provider framework with timeouts, retries, shared rate budgets, host
  allowlists and health status.
- **Enrichment and deduplication**: country resolution, location checks and
  deterministic grouping of duplicate reports.
- **Intelligence pipeline**: rule-based classification, entities,
  relationships, evidence passages and cited summaries, with an optional
  language model (Anthropic or any OpenAI-compatible server) whose output is
  verified against the source text.
- **AI analyst** (`/ai-intelligence`): answers questions only from stored
  records, with quoted passages, citations and stated limitations; works
  without a model.
- **Evidence and source verification**, **event correlation** with labelled
  relationships, **country profiles** (`/countries`), the **Global Impact
  Graph** (`/impact-graph`), the **Scenario Lab** of deterministic, labelled
  hypothetical models (`/scenario-lab`) and **historical replay** with source
  coverage gaps and CSV export (`/replay`).
- **Public REST API** under `/api/v1` with earthquake, weather and news feeds,
  a server-sent event stream, optional API keys, rate limits and usage counts.
- **Read-only MCP server** for AI assistants (`apps/mcp`).
- **Python and TypeScript SDKs** and the `worldnexus` CLI (`sdks/`), not yet
  published to PyPI or npm.
- **Production deployment**: non-root images, `docker-compose.prod.yml` with
  Caddy (automatic HTTPS), separate database roles, Prometheus metrics,
  backup, restore and rollback procedures, VPS and managed-hosting guides.
- **Quality**: strict typing (mypy, TypeScript), backend, frontend, MCP and SDK
  test suites, nine Playwright journeys, a security audit with fixes, and a
  read-API benchmark.
- **Community**: issue forms, labels, contribution, community,
  configuration and troubleshooting guides.

### Known limitations

- Only three data sources. The finance, cyber, maritime, geopolitics,
  climate, infrastructure and technology sections in the sidebar are marked
  "Soon" and show nothing yet.
- Open-Meteo's free API is for non-commercial use only; a commercial
  deployment needs an Open-Meteo plan or the provider left off.
- No user accounts: the admin API is protected by a single token.
- No continuous integration workflow yet; suites run locally.
- End-to-end journeys run in desktop Chromium only.
- No prebuilt container images and no published SDK packages yet.

[Unreleased]: https://github.com/siddartha-ai/world/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/siddartha-ai/world/releases/tag/v0.1.0
