# ADR-0023: Routing, server state, API client and the application shell

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** WorldNexus maintainers

## Context

ADR-0007 chose TanStack Query for server state, a client generated from the
OpenAPI document, and deferred the routing library "to Phase 1 when the
first second page exists". The application shell now introduces thirteen
sections, each with its own URL, so the routing decision is due, and the
first API calls from the browser need the generated client.

Constraints: TypeScript strict with no hand-written API types; pages must be
lazy-loaded so the globe's WebGL code only downloads where it is used;
filters must live in the URL so views can be bookmarked and shared; no
global client-state library without a proven need (ADR-0007).

## Decision

- **React Router 8** (`react-router`, MIT) in data-router mode
  (`createBrowserRouter`). One route table in `apps/web/src/app/routes.tsx`;
  every page is a `React.lazy` component declared in `app/pages.ts`.
  Each section is listed once in `app/navigation.ts` with a status:
  `available` sections render their page, `coming-soon` sections render an
  honest placeholder that names the roadmap phase and shows no sample data.
- **URL state for filters.** App-wide filters (time `range` and `country`)
  are query parameters read through `useGlobalFilters()`. Navigation links
  carry them between sections. Defaults are left out of the URL.
- **TanStack Query 5** for every server read, wrapped in per-feature hooks.
- **openapi-typescript 7** (dev dependency) generates
  `src/lib/api/schema.d.ts` from a committed snapshot of the backend's
  OpenAPI document (`src/lib/api/openapi.json`); `make api-client`
  regenerates both. **openapi-fetch** (MIT, about 6 kB) is the typed fetch
  wrapper; `unwrap()` returns the envelope's `data` or throws an `ApiError`
  carrying the Problem Details `code` and `request_id`.
- **Same-origin API.** The browser calls `/api/v1/...` on its own origin. In
  development the Vite server proxies `/api` to the backend
  (`API_PROXY_TARGET`, server-side only), so CORS is not needed and no
  backend URL is baked into the bundle. Production serving is decided with
  the deployment target (roadmap Phase 8).
- **Shell layout.** A sidebar (collapsible on desktop, an icon rail on
  tablets, a drawer on phones), a top bar with global search (Ctrl+K / ⌘K or
  `/`), country and time-range selectors, system notifications and
  display preferences, and a main area where routed pages render inside
  `Suspense` and a route error boundary.
- **Notifications are system notifications.** They are derived from the
  API's readiness and each enabled provider's observed health. Event alerts
  need server-side watchlists and accounts, which do not exist yet.
- **Preferences** (theme and motion) are stored in `localStorage`; motion
  "reduce" sets `html[data-motion=reduce]`, which switches animations off
  like the OS setting does, and `useReducedMotion()` exposes it to code.

## Consequences

- Section code splits naturally; adding a section is one entry in
  `navigation.ts` plus one lazy page.
- The OpenAPI snapshot can drift from the backend; `make api-client` must be
  run after an API change, and the API test suite compares the snapshot
  with the live document when both are available.
- Three new runtime dependencies (react-router, @tanstack/react-query,
  openapi-fetch) and one dev dependency (openapi-typescript), all MIT.

## Alternatives considered

- **TanStack Router:** typed search params are attractive for URL-driven
  filters, but it adds a code-generation plugin and a less familiar API;
  React Router plus a small typed parser per feature covers the need.
- **Orval or openapi-generator for the client:** generate hooks and classes
  we would then work around; openapi-typescript generates types only and
  keeps the runtime wrapper tiny.
- **Calling the API cross-origin with CORS:** works, but bakes a backend URL
  into the bundle and needs CORS in every environment.
- **A client-state store (Zustand, Redux):** global filters fit in the URL
  and server state fits in TanStack Query; no remaining state needs a store.
