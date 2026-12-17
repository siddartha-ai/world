# ADR-0007: Frontend: React, TypeScript, Vite, Tailwind, shadcn/ui, globe.gl

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** WorldNexus maintainers

## Context

The UI centers on an interactive 3D globe with overlays, side panels, filters,
timelines and data tables. It must be accessible and fast to iterate on.

## Decision

- **React + TypeScript** (strict mode, no `any` without a justifying comment),
  built and served in development by **Vite**.
- **Tailwind CSS** for styling, **shadcn/ui** for accessible primitives. shadcn
  components are copied into `src/components/ui/` and become our code.
- **globe.gl** (on **Three.js**) for the 3D globe, isolated in
  `src/features/globe`, lazy-loaded.
- **TanStack Query** for server state (caching, polling intervals, retries).
  No global client-state library until a real need appears; React state and
  context first.
- API types and client generated from the backend OpenAPI document.
- Routing library chosen in Phase 1 when the first second page exists.

## Consequences

- Fast dev server and builds; a familiar stack for contributors.
- Owning shadcn components means we maintain them, in exchange for no
  version lock-in and full control over accessibility fixes.
- globe.gl gives a working globe quickly; if it limits us, Three.js is
  directly accessible underneath.

## Alternatives considered

- **Next.js:** SSR is not needed for a data-heavy authenticated app; adds a
  server runtime.
- **CesiumJS / deck.gl:** powerful geospatial engines; Cesium is heavy, deck.gl
  is strongest for 2D maps. Revisit if globe.gl cannot handle required scale.
- **Redux / Zustand now:** no proven need yet.
