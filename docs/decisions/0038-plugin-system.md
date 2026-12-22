# ADR-0038: Plugin system for providers, classifiers and map layers

- **Status:** Accepted
- **Date:** 2026-12-20
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

Playbook Prompt 31 asked for a plugin architecture so community developers can
contribute data providers, event classifiers, visualization layers and
intelligence tools independently, with manifests, version compatibility,
permission declarations, registration, configuration, error isolation,
documentation, a testing framework, one example plugin and a contributor guide.
Plugins must not receive unrestricted access to user credentials or
administrative operations.

What already existed: providers are discovered from the
`worldnexus.providers` entry-point group (ADR-0019) and checked on
registration (metadata, host allowlist, rate budgets), but anything installed
in that group is trusted and loaded unconditionally. The analysis pipeline
(ADR-0024) has fixed stages. The web app is a single Vite build. The MCP server
(ADR-0035) already lets AI assistants use WorldNexus as a tool.

## Decision

1. **A plugin is an installed Python package** exposing one `Plugin` object
   under a new entry-point group, `worldnexus.plugins`. The plugin API lives in
   `worldnexus.plugins` (`apps/api/src/worldnexus/plugins/`), which imports
   nothing from `worldnexus.modules`, so modules depend on it without cycles.
   No new runtime dependency, process, data store or table.
2. **Manifest** (`PluginManifest`, validated by Pydantic): id (the entry-point
   name), name, semantic version, description, authors, licence, homepage,
   the plugin API version it was built for, permissions and network hosts.
3. **Version compatibility**: the host implements plugin API **1.0**. A plugin
   built for `M.m` loads when `M` equals the host's major version and `m` is
   not newer than its minor. Minor versions only add; breaking changes bump the
   major version and are listed in the changelog.
4. **Permissions** are declared and each contribution must be covered:
   `network` (with `network_hosts`), `ingest_events` (providers; also needs
   `network`), `classify_text` (classifiers), `define_layers` (map layers).
   No permission exists for database sessions, application settings, other
   credentials or admin routes, so none can be requested.
5. **Off until enabled**: installed plugins are not even imported unless their
   id is in `PLUGINS_ENABLED`. Each enabled plugin passes five gates (import,
   identity, compatibility, configuration, contributions); a failure marks
   that plugin `failed` with an operator-facing reason, never an exception
   message or a configuration value, and everything else carries on.
6. **Configuration**: a plugin declares a `PluginSettings` subclass, read only
   from `PLUGIN_<ID>_*` variables and passed to its `contribute` function.
   Providers keep reading their own `PROVIDER_<SLUG>_*` (ADR-0019).
7. **Contributions in version 1**:
   - **Providers**: ordinary `BaseProvider` classes, registered after the
     built-in ones. The slug must be the plugin id or start with `<id>-`, so
     a plugin cannot replace a built-in provider; its allowed hosts must be
     within the manifest's `network_hosts`; a rejected provider rejects the
     whole plugin. The provider framework's limits (HTTPS only, host
     allowlist, timeouts, size limits, rate budgets) apply unchanged, and the
     data-source review rule (CLAUDE.md §2.7) applies to the plugin's own docs.
   - **Classifiers**: pure functions from bounded text (20,000 characters) to
     an optional `CategorySuggestion`. They run inside the classification
     stage (version `k3`), behind a guard that catches exceptions and
     malformed answers and switches a classifier off after five failures in a
     row. Suggestions are checked against the taxonomy and always recorded;
     one is applied only when nothing else classified the text, as
     `method=plugin`, marked uncertain, with confidence capped at 0.60. A
     plugin never overrides the provider, the rules or a verified model answer.
   - **Map layers**: declarative only, a title plus categories and
     severities. The web app's Global Overview lists them and applies them as
     its existing filters; layers naming unknown categories are dropped.
8. **Status**: `GET /api/v1/plugins` (every plugin's state and contributions)
   and `GET /api/v1/plugins/layers` (public, like `/providers`, rate limited
   like every route).
9. **Testing kit**: `worldnexus.plugins.testing` runs a plugin through the
   server's own gates with a given environment (`load_plugin`), lists problems
   (`plugin_problems`, `assert_plugin_valid`), and runs classifiers on
   synthetic sample texts and the author's own (`classify`).
10. **Example**: `plugins/multilingual-hazards`, a classifier for hazard words
    in six languages plus a "Severe natural disasters" layer, with tests that
    use the kit (`make test-plugins`).

## Amendment, 2026-12-22: briefing tools (plugin API 1.1)

Prompt 31 also asked for intelligence tools, which version 1.0 left out. With
the intelligence briefing in place they have a use that adds no route: a
**briefing tool** is a pure function that receives up to 50 of a briefing's
events (only facts the public API serves) and returns up to five `Finding`s,
each naming the events it rests on. It needs the new permission
`analyze_events`. The host runs it in a thread with a one-second limit behind
the same kind of guard as classifiers, drops a tool's whole answer if it cites
an event it was not given, and labels every finding with the plugin. Findings
are returned with the briefing and never stored, so they cannot become
evidence for anything else. A tool that hangs keeps its thread until it
returns; after five failures in a row it is no longer called. Version 1.0
plugins load unchanged.

## Consequences

- Third-party providers, classifiers and layers no longer need changes to
  WorldNexus itself, and an operator sees exactly what each plugin may do
  before enabling it.
- **Plugins are trusted code, not sandboxed.** They run in the API and worker
  processes. The permissions limit what the host *hands* a plugin (no
  settings, sessions, admin routes or other credentials) and what it accepts
  back; they cannot stop deliberately malicious Python from reading the
  process environment or opening sockets. Operators must review a plugin's
  code before enabling it, as with any dependency. Real isolation (a
  subprocess or WebAssembly boundary) is left until a plugin needs it; the
  manifest and permissions are designed so it can be added without changing
  plugins.
- Changing the enabled plugins does not re-run past analysis jobs; new
  records get the new classifiers.
- Bumping the classification stage to `k3` changes the pipeline version, so
  stored records are re-analysed once.

## Alternatives considered

- **Frontend code plugins (visualization components, JavaScript)**: rejected
  for now. Loading third-party scripts into the app would bypass the content
  security policy (ADR-0037) and give plugin code the user's session. Layers
  stay declarative.
- **Intelligence tool plugins (new analyst tools or endpoints)**: not in
  version 1. Plugins cannot add routes (that would be an administrative
  surface), and the MCP server already lets external AI tools build on the
  public API. A future, permissioned "tool" contribution can be added as plugin
  API 1.1 *(done for briefings, see the amendment)*.
- **Plugins in the existing `worldnexus.providers` group**: no manifest,
  permissions or opt-in; kept for built-in providers only.
- **A plugin marketplace or remote installation**: out of scope; plugins are
  installed like any Python package by the operator.
