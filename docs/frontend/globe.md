# The 3D globe

How the globe is built and why it is fast enough on ordinary laptops.
Decision record: [ADR-0029](../decisions/0029-globe-rendering-and-events-read-api.md).

## Pieces

| Where | What |
|---|---|
| `features/globe/globe-view.tsx` | `GlobeView`: the only code that touches globe.gl / Three.js. Takes plain `GlobeMarker`s, theme colors and `reducedMotion`; reports `onMarkerClick`, `onMarkerHover`, `onAltitudeChange`. Accepts a `flyTo` target. |
| `features/globe/clustering.ts` | `cellSizeForAltitude`, `aggregate`, `sphericalMean`: pure, unit-tested. |
| `features/overview/markers.ts` | Turns API features into markers: color by category, height by severity, cluster size by count. |
| `features/overview/globe-panel.tsx` | Wires markers, clustering, selection and tooltips to `GlobeView`. |
| `features/overview/overview-page.tsx` | URL-driven filters, data fetching, loading/empty/error overlays, list view, status bar, detail drawer. |

`GlobeView` never fetches and never reads the URL, so it can be reused by
other pages (dashboard, replay) with different data.

## Data

- Markers come only from `GET /api/v1/events/points`. With no ingested
  events the globe is empty and says so; there are no sample markers.
- The request carries every filter (categories, severities, country, region
  box, time range), so filtering happens in PostGIS, not in the browser.
- The answer is capped (5,000 by default) and says when it was truncated; the
  status bar then reads "Showing the newest N of M events".
- Events without a primary point, or whose point enrichment flagged as
  suspect, are not drawn. The list view and the detail drawer show the rest.
- Refetched every 60 s; the previous answer stays on screen while a new one
  loads.

## Performance decisions

| Decision | Why |
|---|---|
| Lazy chunk (`import("globe.gl")` inside an effect) | The shell and other pages never download the ~600 kB gzip globe stack. |
| Pixel ratio capped at 2 (`MAX_PIXEL_RATIO`) | A 3× or 4K backing store multiplies fill cost with no visible gain on a globe. |
| `powerPreference: "default"` | Lets macOS keep dual-GPU laptops on the integrated GPU; the scene is light. |
| Vector outlines (Natural Earth 1:110m, ~108 kB, 40 kB gzip) instead of photo textures | No multi-MB image downloads or GPU texture memory; colors follow the theme. |
| Grid clustering by camera altitude (8°/4°/2°/1°/off) | Caps object count and hover hit-testing at any zoom. Cells widen toward the poles so they cover similar ground. |
| `pointResolution(8)` | Eight-sided cylinders: about a quarter of the triangles of the default. |
| `pointsMerge(false)` | Keeps per-marker picking for hover and click; clustering keeps the count low enough that merging is unnecessary. |
| Rendering paused when off screen or the tab is hidden | `IntersectionObserver` + `visibilitychange`; no frames nobody sees, no battery drain. |
| Explicit disposal on unmount | `_destructor()`, `renderer.dispose()`, `forceContextLoss()`, then the mount is emptied, so leaving and returning does not leak WebGL contexts. |
| No React re-render per frame | Handlers are read from a ref; React only re-renders on hover changes and data changes. |

## Motion and accessibility

- Auto-rotation, damping and marker transitions are off when the OS or the
  in-app preference asks for reduced motion; camera moves are instant.
- Auto-rotation also stops as soon as the user drags, zooms or uses keys.
- The globe region is focusable: arrow keys rotate, `+`/`-` zoom.
- The canvas is `aria-hidden`; the **List** view shows the same events in a
  sortable table and is the accessible view of the globe.
- Without WebGL the globe is replaced by a message and a button to the list.
- Tooltips are React text, so source titles are escaped.

## Known limits

- Clusters split at cell edges; clicking a cluster zooms in to resolve it.
- Region presets are WorldNexus's own approximate boxes, not boundaries.
- Markers are not yet sized by precision (city vs. country centroid); the
  detail view states the precision.
