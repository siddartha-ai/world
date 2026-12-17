# ADR-0003: Monorepo with apps/ layout

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** WorldNexus maintainers

## Context

The project has a Python backend, a TypeScript frontend, end-to-end tests,
infrastructure config and documentation. The API contract between backend and
frontend changes often early on.

## Decision

Use a single Git repository:

- `apps/api/` for the Python backend (src layout: `src/worldnexus/`)
- `apps/web/` for the React frontend
- `e2e/` for Playwright tests that exercise the whole system
- `docs/`, `infra/`, `scripts/`, `.github/` at the root

We do not add a JavaScript monorepo orchestrator (Nx, Turborepo) or a shared
`packages/` directory now. With one frontend app there is nothing to share yet;
the generated API client lives inside `apps/web/src/lib/api/`. We revisit this
if a second TypeScript consumer appears.

## Consequences

- Backend and frontend changes to the API contract land in one pull request.
- One place for issues, docs and CI.
- Each app keeps its own toolchain and lockfile; CI runs jobs per path.
- The `src/` layout for Python prevents tests from accidentally importing the
  package from the working directory instead of the installed one.

## Alternatives considered

- **Separate repositories per app:** cleaner permissions, but contract changes
  need coordinated releases across repos.
- **Nx/Turborepo workspace:** useful at larger scale, unnecessary dependency now.
