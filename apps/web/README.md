# apps/web: WorldNexus frontend

React + TypeScript (strict) + Vite, Tailwind CSS, shadcn/ui, globe.gl,
TanStack Query. See [ARCHITECTURE.md §6](../../docs/architecture/ARCHITECTURE.md#6-frontend-architecture).

**Status: Phase 1.** Vite + React + TypeScript (strict) shell with ESLint,
Prettier and Vitest, Tailwind CSS 4 and shadcn/ui, and the design system:
tokens, themes, typography, severity scale and accessible primitives
([docs/frontend/design-system.md](../../docs/frontend/design-system.md),
[ADR-0022](../../docs/decisions/0022-frontend-design-system.md)). TanStack
Query comes later in Phase 1. Run through the root `Makefile` (see
[docs/development.md](../../docs/development.md)); scripts are in
`package.json`, exact versions in `pnpm-lock.yaml`.

```
src/
  app/             shell, providers, routing, error boundaries
  components/ui/   shadcn/ui primitives (domain-free)
  components/      shared composite components (used by 2+ features), e.g. severity.tsx
  features/<name>/ feature folders; import other features only via index.ts
  lib/             generated API client (lib/api, later), cn(), severity scale, sorting
  styles/          tokens.css (theme tokens), globals.css (Tailwind entry)
public/            static assets
tests/             Vitest tests not colocated with components
```
