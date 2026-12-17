# apps/web: WorldNexus frontend

React + TypeScript (strict) + Vite, Tailwind CSS, shadcn/ui, globe.gl,
TanStack Query. See [ARCHITECTURE.md §6](../../docs/architecture/ARCHITECTURE.md#6-frontend-architecture).

**Status: Phase 1.** Vite + React + TypeScript (strict) shell with ESLint,
Prettier and Vitest. Tailwind, shadcn/ui and TanStack Query come later in
Phase 1. Run through the root `Makefile` (see
[docs/development.md](../../docs/development.md)); scripts are in
`package.json`, exact versions in `pnpm-lock.yaml`.

```
src/
  app/             shell, providers, routing, error boundaries
  components/ui/   shadcn/ui primitives (domain-free)
  components/      shared composite components (used by 2+ features)
  features/<name>/ feature folders; import other features only via index.ts
  lib/             generated API client (lib/api), small utilities
  styles/          Tailwind entry and design tokens
public/            static assets
tests/             Vitest tests not colocated with components
```
