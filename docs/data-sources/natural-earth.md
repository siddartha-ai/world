# Natural Earth outlines and place names

Reference geometry, not a feed: bundled with the web app and drawn as the
globe's coasts, borders and names. No connector and no runtime network requests.

| Field | Value |
|---|---|
| Owner / publisher | Natural Earth (naturalearthdata.com), supported by NACIS; packaged as TopoJSON by the `world-atlas` project (Mike Bostock) |
| Homepage | https://www.naturalearthdata.com/, https://github.com/topojson/world-atlas |
| Endpoint(s) used | None. `world-atlas/countries-50m.json` (npm `world-atlas` 2.0.2, Natural Earth 4.1.0, Admin 0 countries 1:50m) for the 3D globe's outlines and country names, `ne_10m_populated_places_simple` (Natural Earth 5.1.2) for its city names and `world-atlas/land-110m.json` (land 1:110m) for the mobile companion's simplified globe and the Country Intelligence map, each bundled into a lazily loaded chunk |
| Domain / module | web: `features/globe`, `features/mobile`, `features/countries`, `lib/places.ts`, `lib/land.ts` |
| License | Natural Earth: public domain. `world-atlas` package: ISC |
| Terms of use | https://www.naturalearthdata.com/about/terms-of-use/ ("All versions of Natural Earth raster + vector map data found on this website are in the public domain"). Reviewed 2026-12-18 |
| Storage permitted? | Yes |
| Redistribution / display permitted? | Yes |
| Attribution required | Not required; credited in NOTICE as a courtesy |
| Authentication | None |
| Environment variables | None |
| Access model | open (bundled file) |
| Rate limits | Not applicable |
| Polling interval | Not applicable; updated by bumping the package |
| Raw payload retention | Not applicable |
| Reviewed by / date | WorldNexus maintainers, 2026-12-18 |

## Notes

- Outlines are drawn for orientation only. Country attribution of events
  comes from the events and enrichment data (ISO 3166-1, see
  [iso-3166.md](iso-3166.md)), never from these shapes. An event page uses them
  to name the nearest city and to say that a point without a country is at sea.
- Natural Earth shows de facto boundaries; disputed areas follow its
  conventions, which WorldNexus does not endorse.
- The names are generated, not typed: in `apps/web`,
  `node scripts/build-country-labels.mjs` writes `country-labels.json` from the
  bundled 1:50m countries (abbreviations written out, each name at the roomiest
  point of the country's largest landmass), and
  `node scripts/build-city-labels.mjs <file>` writes `city-labels.json` from
  https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_10m_populated_places_simple.geojson
  (sha256 `fd3fa867a320cbd5c5b6bb5bc550afeec2939fb2cef688e508007282a55ac42f`),
  keeping the 3,158 places shown up to zoom 6.1, with the country of those with
  1,000 people or more.
