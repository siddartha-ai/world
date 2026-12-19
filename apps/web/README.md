# apps/web: WorldNexus frontend

React + TypeScript (strict) + Vite, Tailwind CSS, shadcn/ui, globe.gl,
TanStack Query. See [ARCHITECTURE.md §6](../../docs/architecture/ARCHITECTURE.md#6-frontend-architecture).

**Status: Phase 1.** Vite + React + TypeScript (strict) shell with ESLint,
Prettier and Vitest, Tailwind CSS 4 and shadcn/ui, and the design system:
tokens, themes, typography, severity scale and accessible primitives
([docs/frontend/design-system.md](../../docs/frontend/design-system.md),
[ADR-0022](../../docs/decisions/0022-frontend-design-system.md)), and the
application shell: React Router with lazy-loaded sections, TanStack Query,
the generated API client and URL-driven global filters
([ADR-0023](../../docs/decisions/0023-routing-server-state-and-app-shell.md)). Run through the root `Makefile` (see
[docs/development.md](../../docs/development.md)); scripts are in
`package.json`, exact versions in `pnpm-lock.yaml`.

```
src/
  app/             providers, route table (routes.tsx), sections (navigation.ts), lazy pages (pages.ts)
  components/ui/   shadcn/ui primitives (domain-free)
  components/      shared composite components (used by 2+ features), e.g. severity.tsx
  features/<name>/ feature folders; import other features only via index.ts
  lib/             generated API client (lib/api), preferences, formatting, cn(), severity, sorting
  styles/          tokens.css (theme tokens), globals.css (Tailwind entry)
public/            static assets
tests/             Vitest tests not colocated with components
```

## Sections and routing

Sections are listed once in `src/app/navigation.ts`. A `coming-soon` section
renders an honest placeholder; to ship one, add its lazy page to
`src/app/pages.ts`, map it in `PAGES` in `src/app/routes.tsx` and set its
status to `available`. Global filters (`?range=` and `?country=`) are read
with `useGlobalFilters()` from `@/features/shell`.

## Globe and events

`@/features/globe` holds `GlobeView`, a data-free wrapper around globe.gl, and
the clustering helpers; `@/features/events` holds the events API hooks,
category styles and the event detail drawer; `@/features/overview` is the
Global Overview page that connects them. See
[docs/frontend/globe.md](../../docs/frontend/globe.md) for performance and
accessibility decisions, and [docs/frontend/dashboard.md](../../docs/frontend/dashboard.md)
for the dashboard's panels, counts and resilience rules. `@/features/explorer`
holds Live Intelligence (`/live`) and the event page (`/events/:id`); see
[docs/frontend/explorer.md](../../docs/frontend/explorer.md).

## API client

The browser calls `/api/v1` on its own origin; the Vite dev server proxies it
to the API (`API_PROXY_TARGET`). Types are generated, never hand-written:
after changing an API route or schema run `make api-client`, which writes
`src/lib/api/openapi.json` (a snapshot of the contract) and
`src/lib/api/schema.d.ts`. Read data with TanStack Query hooks that call
`unwrap(api.GET(...))` from `@/lib/api`.
