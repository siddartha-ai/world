# Natural Earth country outlines (via world-atlas)

Reference geometry, not a feed: bundled with the web app and drawn as the
globe's country outlines and dotted land. No connector and no runtime network requests.

| Field | Value |
|---|---|
| Owner / publisher | Natural Earth (naturalearthdata.com), supported by NACIS; packaged as TopoJSON by the `world-atlas` project (Mike Bostock) |
| Homepage | https://www.naturalearthdata.com/, https://github.com/topojson/world-atlas |
| Endpoint(s) used | None. `world-atlas/countries-110m.json` (npm `world-atlas` 2.0.2, Natural Earth 4.1.0, Admin 0 countries 1:110m) for the 3D globe and `world-atlas/land-110m.json` (land 1:110m) for the mobile companion's simplified globe, each bundled into a lazily loaded chunk |
| Domain / module | web: `features/globe`, `features/mobile` |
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
  [iso-3166.md](iso-3166.md)), never from these shapes.
- Natural Earth shows de facto boundaries; disputed areas follow its
  conventions, which WorldNexus does not endorse.
