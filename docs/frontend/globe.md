# The 3D globe

How the globe is built and why it is fast enough on ordinary laptops.
Decision record: [ADR-0029](../decisions/0029-globe-rendering-and-events-read-api.md).

## Pieces

| Where | What |
|---|---|
| `features/globe/globe-view.tsx` | `GlobeView`: the only component that touches globe.gl, which runs the camera, the render loop and marker picking. Takes plain `GlobeMarker`s, theme colors, the `time` to light the globe for and `reducedMotion`; reports `onMarkerClick`, `onMarkerHover`, `onAltitudeChange`. Accepts a `flyTo` target. |
| `features/globe/globe-scene.ts` | `createGlobeScene`: everything that is drawn, as our own Three.js layers and shaders. |
| `features/globe/land.ts` | Land mask, land dots and coastal glow from the bundled outline: unit-tested. |
| `features/globe/sun.ts` | `subsolarPoint`: where the sun is overhead at a moment. Pure, unit-tested. |
| `features/globe/clustering.ts` | `cellSizeForAltitude`, `aggregate`, `sphericalMean`: pure, unit-tested. |
| `features/overview/markers.ts` | Turns API features into markers: color by category, beam height by severity, cluster size by count, ripples for recent or severe events. |
| `features/overview/globe-panel.tsx` | Wires markers, clustering, selection and tooltips to `GlobeView`. |
| `features/overview/overview-page.tsx` | URL-driven filters, data fetching, loading/empty/error overlays, list view, status bar, detail drawer. |

`GlobeView` never fetches and never reads the URL, so it can be reused by
other pages (dashboard, replay) with different data.

## What is drawn, and what it means

| Drawn | Meaning |
|---|---|
| Land dots, land fill, borders | Natural Earth outlines ([source](../data-sources/natural-earth.md)). The dots are a texture, not data. |
| Light and dark sides | The real day and night at the time shown, computed from the sun's position (Astronomical Almanac low-precision formula) with a drawn twilight. Now on the overview, refreshed each minute; the end of the current step in Historical Replay. |
| Glowing marker | One event or one cluster, in its category color. Cluster size grows with the event count. |
| Beam height | Severity. |
| Ripples | The event happened in the hour before the time shown, or is severe or extreme. Forecasts of future events do not ripple. |
| Dashed ring | The selected event, or the cluster it is in. |
| Stars, atmosphere, coastal glow | Decoration. The stars are a fixed random pattern, not a star catalogue. |

A key in the corner of the globe explains height, ripples and the time of the
day and night. Nothing that looks like an event or a connection is decorative:
the globe has no invented markers, arcs or city lights.

Colors are the `--globe-*` tokens in `styles/tokens.css`, muted so that the
category colors of the markers stand out. The shaders write token values to
the screen unchanged.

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
| Outlines (Natural Earth 1:110m, ~108 kB, 40 kB gzip) instead of photo textures | No multi-MB image downloads; colors follow the theme. The land mask is rasterized in the browser from the same outlines (two one-channel textures, about 2 MB of GPU memory). |
| One draw call per layer | Dots, borders, marker cores and beams are each a single instanced or merged mesh, instead of a mesh per country. |
| Grid clustering by camera altitude (8°/4°/2°/1°/off) | Caps object count and hover hit-testing at any zoom. Cells widen toward the poles so they cover similar ground. |
| Drawn shapes opt out of raycasting | Hover tests only globe.gl's nearly transparent marker cylinders, never the dots. |
| `pointResolution(8)` | Eight-sided pick cylinders: about a quarter of the triangles of the default. |
| `pointsMerge(false)` | Keeps per-marker picking for hover and click; clustering keeps the count low enough that merging is unnecessary. |
| Rendering paused when off screen or the tab is hidden | `IntersectionObserver` + `visibilitychange`; no frames nobody sees, no battery drain. |
| Explicit disposal on unmount | `_destructor()`, `renderer.dispose()`, `forceContextLoss()`, then the mount is emptied, so leaving and returning does not leak WebGL contexts. |
| No React re-render per frame | Handlers are read from a ref; React only re-renders on hover changes and data changes. |

## Motion and accessibility

- Auto-rotation, damping, ripple movement and marker growth are off when the OS or the
  in-app preference asks for reduced motion; camera moves are instant and
  ripples become still rings.
- The whole-world view turns slowly. It waits while the pointer is over the
  globe, stops when the user drags, zooms, uses keys or picks a region, and
  has a pause/resume button.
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
