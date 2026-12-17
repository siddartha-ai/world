# ADR-0013: Developer tooling: uv, pnpm, Ruff, mypy, ESLint, Prettier

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** WorldNexus maintainers

## Context

Consistent, fast tooling reduces friction and review noise. Each extra tool is
a dependency to maintain, so the set should be small.

## Decision

- **Python:** `uv` for environments, dependency resolution and the lockfile
  (`uv.lock`); **Ruff** for linting and formatting; **mypy --strict** for types;
  `pyproject.toml` as the single config file.
- **TypeScript:** `pnpm` for packages (`pnpm-lock.yaml`); **ESLint** (typescript-eslint)
  and **Prettier**; `tsc --noEmit` for type checking.
- **Editor baseline:** `.editorconfig` at the root.
- **CI:** GitHub Actions, added in Phase 1 once there is code to check.
- **Pre-commit hooks:** optional for contributors, never the only enforcement.

## Consequences

- Fast installs and reproducible lockfiles in both ecosystems.
- Contributors need `uv` and `pnpm` installed (documented in README).

## Alternatives considered

- **Poetry / pip-tools:** slower and more moving parts than uv.
- **npm / Yarn:** workable; pnpm is faster and stricter about phantom dependencies.
- **Biome instead of ESLint + Prettier:** promising single tool, but ESLint has
  the plugin coverage (React hooks, a11y) we need.
