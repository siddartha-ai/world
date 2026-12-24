# The 3D globe

How the globe is built and why it is fast enough on ordinary laptops.
Decision record: [ADR-0029](../decisions/0029-globe-rendering-and-events-read-api.md).

## Pieces

| Where | What |
|---|---|
| `features/globe/globe-view.tsx` | `GlobeView`: the only component that touches globe.gl, which runs the camera, the render loop and marker picking. Takes plain `GlobeMarker`s, theme colors, the `time` to light the globe for and `reducedMotion`; reports `onMarkerClick`, `onMarkerHover`, `onAltitudeChange`. Accepts a `flyTo` target. |
| `features/globe/globe-scene.ts` | `createGlobeScene`: everything that is drawn, as our own Three.js layers and shaders. |
| `features/globe/label-layer.ts` | Country and city names on a 2D canvas over the globe, redrawn with each frame. |
| `features/globe/live.ts` | What the live layers look like to the globe, and where the space station is at a moment. Pure, unit-tested. |
| `features/live/` | The live layers' data, their switches and their lines in the key. |
| `features/globe/callout.ts` | `placeCallout`: where the selected event's card goes. Pure, unit-tested. |
| `features/globe/geometry.ts` | Places to scene directions and screen positions. |
| `features/globe/sun.ts` | `subsolarPoint`: where the sun is overhead at a moment. Pure, unit-tested. |
| `features/globe/clustering.ts` | `cellSizeForAltitude`, `aggregate`, `sphericalMean`: pure, unit-tested. |
| `features/overview/markers.ts` | Turns API features into markers: color by category, beam height by severity, cluster size by count, ripples for recent or severe events. |
| `features/overview/globe-panel.tsx` | Wires markers, clustering, selection, tooltips and the selected event's card to `GlobeView`. |
| `features/overview/overview-page.tsx` | URL-driven filters, data fetching, loading/empty/error overlays, list view, status bar, detail drawer. |

`GlobeView` never fetches and never reads the URL, so it can be reused by
other pages (dashboard, replay) with different data.

## What is drawn, and what it means

| Drawn | Meaning |
|---|---|
| The Earth by day and by night | NASA satellite imagery ([source](../data-sources/nasa-earth-imagery.md)): a cloud-free composite and city lights. Neither is live; the lights are typical ones, not tonight's. The shader dims the day image for the ground at night and calms the sea. |
| Coasts and borders | Natural Earth outlines ([source](../data-sources/natural-earth.md)). |
| NAMES in capitals, names with a dot | Countries and territories, and cities, from Natural Earth. More appear as you zoom in; names that would overlap are left out. |
| Light and dark sides | The real day and night at the time shown, computed from the sun's position (Astronomical Almanac low-precision formula) with a drawn twilight. Now on the overview, refreshed each minute; the end of the current step in Historical Replay. |
| Glowing marker | One event or one cluster, in its category color. Cluster size grows with the event count. |
| Beam height | Severity. |
| Ripples | The event happened in the hour before the time shown, or is severe or extreme. Forecasts of future events do not ripple. |
| Three wide rose rings, a line and a card | The selected event, or the cluster it is in. The globe flies to it, and the card names its category, severity and time. |
| Green to orange light around the poles | NOAA's aurora forecast for the time in the key: brighter means more likely. Fainter in daylight, where nobody could see it. |
| Small station and its line | The space station where it is now, at its true height, on NASA's predicted path: solid behind it, dashed ahead. |
| Line under a city's name | The temperature and conditions there, from Open-Meteo's weather models. |
| Stars, atmosphere | Decoration. The stars are a fixed random pattern, not a star catalogue. |

A key in the corner of the globe credits the live layers and, under "What the
globe shows", explains height, ripples, rings and the time of the day and night. Nothing that looks like an event or a connection is
decorative: the globe has no invented markers or arcs, and no clouds, which
would look like current weather.

Colors are the `--globe-*` tokens in `styles/tokens.css`. They are the same in
both themes, because a photograph of the Earth in space has no light version.
The shaders write token values to the screen unchanged.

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

### Live layers

The aurora, the space station and city weather are the current state of the
world, not events ([ADR-0043](../decisions/0043-live-layers.md)). They come from
`GET /api/v1/live/*`. Three switches turn them on and off; the choice is kept in
the browser, and a layer that is off is not fetched. The key names each source
and the time of its data. When a source is not enabled or has nothing recent,
the key says so and nothing is drawn. Historical Replay has no live layers.

## Performance decisions

| Decision | Why |
|---|---|
| Lazy chunk (`import("globe.gl")` inside an effect) | The shell and other pages never download the ~600 kB gzip globe stack. |
| Pixel ratio capped at 2 (`MAX_PIXEL_RATIO`) | A 3× or 4K backing store multiplies fill cost with no visible gain on a globe. |
| `powerPreference: "default"` | Lets macOS keep dual-GPU laptops on the integrated GPU; the scene is light. |
| Imagery at 4096 × 2048 (2.2 MB for both images), bundled | Sharp enough for the closest zoom without a tile service, so there are still no third-party requests. The globe is a plain sphere for the moment until they load, and stays usable if they do not. |
| 1:50m outlines | Coasts have to match the imagery when zoomed in. One line layer, about 740 kB, compressed in transit. |
| Names on one 2D canvas | No DOM element per name; names not wanted at the current zoom are skipped before any projection. |
| One draw call per layer | Borders, marker cores and beams are each a single instanced or merged mesh, instead of a mesh per country. |
| Grid clustering by camera altitude (8°/4°/2°/1°/off) | Caps object count and hover hit-testing at any zoom. Cells widen toward the poles so they cover similar ground. |
| Drawn shapes opt out of raycasting | Hover tests only globe.gl's nearly transparent marker cylinders. |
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
