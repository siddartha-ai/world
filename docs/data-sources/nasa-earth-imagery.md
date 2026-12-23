# NASA Earth imagery (Blue Marble and Earth at night)

Reference imagery, not a feed: two images bundled with the web app and drawn
as the 3D globe's surface. No connector and no runtime network requests.

| Field | Value |
|---|---|
| Owner / publisher | NASA (NASA Earth Observatory) |
| Homepage | https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-topography-bathymetry, https://science.nasa.gov/earth/earth-observatory/earth-at-night/ |
| Endpoint(s) used | None. `earth-day.jpg` and `earth-night.jpg` in `apps/web/src/features/globe/assets/`, copied unchanged from `example/img/earth-blue-marble.jpg` and `earth-night.jpg` of npm `three-globe` 2.45.7 (4096 × 2048 pixels each) |
| Domain / module | web: `features/globe` |
| License | NASA imagery: free to reuse, also commercially, unless marked otherwise. `three-globe` package: MIT |
| Terms of use | https://earthobservatory.nasa.gov/ImageUse. Reviewed 2026-12-23 |
| Storage permitted? | Yes |
| Redistribution / display permitted? | Yes, with credit |
| Attribution required | Yes: credit NASA (Earth Observatory). In NOTICE |
| Authentication | None |
| Environment variables | None |
| Access model | open (bundled files) |
| Rate limits | Not applicable |
| Polling interval | Not applicable |
| Raw payload retention | Not applicable |
| Reviewed by / date | WorldNexus maintainers, 2026-12-23 |

## Notes

- **Identification.** The package does not name the images' origin. They were
  identified as NASA's Blue Marble Next Generation (with topography and
  bathymetry) and its composite of city lights by their appearance and file
  names. Which year's night composite it is, is not known.
- The images are composites from many days and are not current: no live clouds,
  snow, fires or power cuts can be read from them. The interface never presents
  them as live. Only the line between day and night is computed for the time
  shown.
- NASA's name is used for credit only; it does not endorse WorldNexus.
- sha256: `earth-day.jpg` `228deba2e4b600146bdcb6cfa359b8ead6aacc2b1c13550a29cd82824cfa1c01`, `earth-night.jpg` `355ab23dd1323315b393d7b91dd2d7ee223a1cbaaba2b48dc72ba90d371ced24`.
