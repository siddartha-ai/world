# Plugins

Plugins add data providers, event classifiers, map layers and briefing tools to WorldNexus
without changing WorldNexus itself. This page is for operators: how plugins
work, what they may do and how to run them. To write one, read the
[contributor guide](contributor-guide.md). The design is
[ADR-0038](../decisions/0038-plugin-system.md).

## What a plugin can contribute

| Contribution | What it is | Permission it needs |
|---|---|---|
| Data provider | A `BaseProvider` class ([providers.md](../providers.md)) that fetches and normalizes records from a documented source | `ingest_events` and `network` (with the hosts it calls) |
| Classifier | A pure function that reads a record's normalized text and may suggest a taxonomy category | `classify_text` |
| Map layer | A named filter (categories and severities) shown on the Global Overview | `define_layers` |
| Briefing tool | A pure function that reads the events of an [intelligence briefing](../architecture/briefings.md) and may report findings about them (plugin API 1.1) | `analyze_events` |

Plugin API version 1.1 has nothing else. In particular plugins cannot add API
routes, read the application's settings, open database sessions, see other
plugins' or providers' credentials, or call admin operations. No permission
exists for those, so a plugin cannot ask for them.

## Enabling a plugin

1. Install it into the Python environment of the API **and** the workers
   (they all load plugins):

   ```bash
   uv pip install worldnexus-plugin-example        # or pip install, or a path
   ```

   For the production images, build your own image on top of
   `worldnexus/api` that installs the plugin, and set `WORLDNEXUS_VERSION` /
   `IMAGE_REGISTRY` to use it ([deployment](../deployment/README.md)).

2. List its id in `PLUGINS_ENABLED` (comma-separated) and set any
   `PLUGIN_<ID>_*` variables its README documents. Installed plugins that are
   not listed are never imported.

   ```bash
   PLUGINS_ENABLED=multilingual-hazards
   PLUGIN_MULTILINGUAL_HAZARDS_MIN_MATCHES=1
   ```

   A plugin that contributes a provider also needs that provider turned on,
   like any provider: `PROVIDER_<SLUG>_ENABLED=true`.

3. Restart the API, workers and beat, then check `GET /api/v1/plugins`.

## States

`GET /api/v1/plugins` lists every installed plugin and every id in
`PLUGINS_ENABLED`:

| State | Meaning |
|---|---|
| `active` | Enabled, passed every check, contributing |
| `disabled` | Installed but not in `PLUGINS_ENABLED` (not imported) |
| `failed` | Enabled but rejected; `reason` says why |
| `missing` | In `PLUGINS_ENABLED` but not installed |

Each enabled plugin is checked in order, and the first failure stops that
plugin only:

1. it imports, and is a `Plugin` whose manifest id equals its entry-point name;
2. its manifest's `api_version` is compatible: same major version as this
   server's plugin API (`plugin_api_version` in the response, now **1.1**)
   and a minor version no newer;
3. its `PLUGIN_<ID>_*` settings are valid (the reason names fields, never
   values);
4. its `contribute` function runs without raising;
5. every contribution has its permission, provider slugs are the plugin id or
   start with `<id>-`, provider hosts are within the manifest's
   `network_hosts`, and names do not repeat. A provider that the provider
   registry rejects (for example a slug already taken) rejects the whole
   plugin.

## How contributions are used

- **Providers** join the provider registry after the built-in ones and behave
  exactly like them: scheduled polls, rate budgets, health on
  `/api/v1/providers`, HTTPS to allowlisted hosts only.
- **Classifiers** run in the analysis pipeline's classification stage, on text
  cut to 20,000 characters. Every suggestion is recorded with the
  classification (`details.plugin_suggestions`) after a taxonomy check. A
  suggestion is applied only when the provider, the rules and any model left
  the text unclassified: it is stored with `method = plugin`, marked
  uncertain, confidence at most 0.60, and the plugin and classifier versions
  in `classifier_version`. A classifier that raises or answers in the wrong
  shape five times in a row is switched off until the process restarts.
- **Layers** appear under "Plugin layers" on the Global Overview. Choosing one
  sets the overview's category and severity filters (press again to clear).
  Layers that name an unknown category are left out.

- **Briefing tools** run each time a briefing is built, on up to 50 of its
  events. They see only facts the public API also serves. Each finding must
  name the events it rests on; findings are shown under "From plugins" with
  the plugin's id. A tool that raises, answers in the wrong shape, cites an
  event it was not given or takes longer than a second adds nothing, and five
  failures in a row switch it off until the process restarts.

Enabling or changing a classifier does not re-run analysis that already
finished; new and changed records use it.

## Trust: plugins are code you run

Permissions limit what WorldNexus hands to a plugin and what it accepts back.
They are **not a sandbox**: a plugin is Python running inside the API and
worker processes, and deliberately malicious code could still read the process
environment or open network connections. Treat a plugin like any other
dependency:

- read its code, or use plugins from authors you trust;
- check its manifest on `GET /api/v1/plugins` (permissions, network hosts,
  licence) before enabling it;
- for a provider, read its data-source documentation (licence, terms,
  attribution, rate limits) as you would for a built-in source.

## Example

[`plugins/multilingual-hazards`](../../plugins/multilingual-hazards/README.md)
suggests natural-disaster subcategories for text in six languages and adds a
"Severe natural disasters" layer and a "Repeated hazards" briefing tool. `make test-plugins` runs its tests.
