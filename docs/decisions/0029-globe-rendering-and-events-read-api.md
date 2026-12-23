# ADR-0029: Globe rendering and the events read API

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** WorldNexus maintainers

## Context

ADR-0007 chose globe.gl on Three.js for the 3D globe and ARCHITECTURE.md
§6.3 sets its boundaries: an isolated component fed plain data, lazy-loaded,
with a non-WebGL view of the same data. The first globe needs to show real
events from the database, filtered by category, region, severity, country
and time, and to stay smooth on Apple Silicon and ordinary laptops with
integrated GPUs.

It also needs read endpoints that did not exist: the events module so far
only wrote events. ADR-0018 and ADR-0021 define what is stored; nothing yet
exposed it to the browser.

## Decision

### Events read API (`modules/events`)

- `GET /api/v1/events`: summaries with search (`q`, title and description,
  case-insensitive), filters (`category` top-level or subcategory slug,
  `country` ISO alpha-2, `severity`, `source`, `start`/`end`, `bbox`) and
  keyset cursor pagination on `(occurred_at, id)`, newest or oldest first.
- `GET /api/v1/events/points`: the newest matching events that have a usable
  primary point, as a GeoJSON FeatureCollection (`[lon, lat]`), with `total`
  and `truncated` so a capped answer says so. Points that enrichment flagged
  as suspect (ADR-0021) are left out rather than drawn at a wrong place.
- `GET /api/v1/events/{id}`: one event with its locations, evidence,
  confidence and the source records it came from (provenance from the
  sources module's public interface).
- `GET /api/v1/events/categories`: the taxonomy for filter controls.
- `GET /api/v1/events/stats` (added with the dashboard): database counts for a time
  window, events per category and per source, and a bucketed timeline; see
  [docs/frontend/dashboard.md](../frontend/dashboard.md).
- `GET /api/v1/events/{id}/related` and `GET /api/v1/events/sources` (added with
  the explorer): the other reports in an event's deduplication group, and the
  sources that reported events (filter options); see
  [docs/frontend/explorer.md](../frontend/explorer.md).
- Only `active` and `resolved` events are listed; `retracted` ones are not.
- Country filters match the event's own country or a country enrichment
  derived. `bbox` crosses the antimeridian when `min_lon > max_lon`.
- Reads live in `read_repository.py` / `read_service.py` / `read_schemas.py`
  beside the existing write path, so the router stays thin and the write
  service is untouched.

### Globe rendering (`apps/web/src/features/globe`)

- **globe.gl 2.46** with **three 0.187** (both MIT). `GlobeView` takes plain
  markers, colors and a reduced-motion flag, and reports clicks, hovers and
  zoom. It never fetches data or holds dashboard state.
- **Country outlines from Natural Earth 1:110m** via the **world-atlas 2.0**
  TopoJSON package (ISC; Natural Earth is public domain), decoded by
  **topojson-client 3.1** (ISC). No raster textures are downloaded, so the
  globe has no third-party runtime requests and adapts to the theme.
- **Own drawing layers** (amended 2026-12-22): globe.gl keeps the camera, the
  render loop and picking; `globe-scene.ts` draws the sphere with real day and
  night, dotted land, borders, atmosphere and glowing markers with its own
  shaders. No new dependency. See [globe.md](../frontend/globe.md).
- **Satellite imagery and names** (amended 2026-12-23): the sphere shows NASA's
  day and night images instead of dotted land, with Natural Earth 1:50m
  outlines and names of countries and cities. This reverses the choice against
  photo textures below: users asked for a globe that looks like the Earth. The
  2.2 MB of images are bundled and load only with the globe; there are still no
  third-party runtime requests and no new dependency.
- **Client-side clustering by zoom.** Markers are grouped into a latitude
  aware grid whose cell size follows the camera altitude (8°, 4°, 2°, 1°,
  then none). The API caps the globe at 5,000 points (10,000 maximum) and
  reports truncation. This replaces §6.3's "aggregate server-side above a
  threshold" for now: at these volumes a grid pass in the browser costs
  well under a frame, and it avoids a round trip per zoom step. Server-side
  aggregation is revisited when a source routinely exceeds the cap.
- **Performance defaults**, documented in
  [docs/frontend/globe.md](../frontend/globe.md): pixel ratio capped at 2,
  `powerPreference: "default"`, low-poly point meshes, rendering paused when
  the globe is off screen or the tab is hidden, and every GPU resource
  released on unmount.
- The whole globe stack (about 600 kB gzip) is a separate, lazily imported
  chunk; the rest of the app does not download it.

## Consequences

- The globe shows only stored events; with providers off it shows an honest
  empty state, never sample markers.
- Clustering is approximate near cell edges: two nearby events can fall in
  neighbouring cells. Clicking a cluster zooms in, which resolves it.
- The globe chunk is large because three-globe bundles its layer code
  (including H3) whether or not a layer is used. It loads only on the
  overview, after the shell is interactive.
- The OpenAPI snapshot grows four paths; `make api-client` keeps it in sync.

## Alternatives considered

- **Raw Three.js:** more control and a smaller bundle, but weeks of work on
  picking, transitions and layers that globe.gl already does. Revisit if
  globe.gl becomes the bottleneck (ADR-0007).
- **CesiumJS / deck.gl GlobeView:** heavier, aimed at terrain or 2D maps.
- **Earth photo textures (NASA Blue Marble)** (rejected 2026-12-18, adopted 2026-12-23): public domain, but several MB
  per load and not theme-aware. Outline polygons read better for an
  intelligence view.
- **Server-side clustering now:** more moving parts for volumes the client
  handles easily today.
