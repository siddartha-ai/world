# ADR-0011: Configuration and secrets via environment

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** WorldNexus maintainers

## Context

The platform needs database URLs, Redis URLs, API keys for some sources and AI
providers. Open-source repositories are a common source of leaked credentials.

## Decision

- Configuration is read from environment variables into a typed
  pydantic-settings `Settings` object; the app fails fast on invalid config.
- `.env.example` lists every variable with non-secret placeholders and is kept
  in sync with `Settings` (a test will assert this from Phase 1).
- `.env` and other secret files are git-ignored. No credential is hardcoded,
  committed, logged, or exposed to the browser.
- Only `VITE_`-prefixed variables reach the frontend, and they must be public.
- Secret scanning runs in CI from Phase 1.

## Consequences

- Twelve-factor compatible; works with any hosting platform's secret store.
- Developers must copy `.env.example` to `.env` once.

## Alternatives considered

- **Config files committed per environment:** invites secrets in Git.
- **External secret manager now:** premature for local-first development;
  the env-var interface lets us add one later without code changes.
