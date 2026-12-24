# USGS earthquakes (real-time GeoJSON feeds)

| Field | Value |
|---|---|
| Owner / publisher | U.S. Geological Survey (USGS), Earthquake Hazards Program |
| Homepage | <https://earthquake.usgs.gov/earthquakes/> |
| Endpoint(s) used | `https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/{feed}.geojson`, default feed `2.5_day` (documented feeds: `significant`, `4.5`, `2.5`, `1.0`, `all` × `hour`, `day`, `week`, `month`) |
| Domain / module | events (`modules/events/connectors/usgs_earthquakes.py`), slug `usgs-earthquakes` |
| License | Public domain: USGS-authored data is a U.S. Government work ([Copyrights and credits](https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits)) |
| Terms of use | [USGS copyrights and credits](https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits); [feed lifecycle policy](https://earthquake.usgs.gov/earthquakes/feed/policy.php) (production feeds stay at least 6 months, 30 days' notice before deprecation). Reviewed 2026-12-18 |
| Storage permitted? | Yes (public domain) |
| Redistribution / display permitted? | Yes. USGS asks for credit |
| Attribution required | Credit requested: "Earthquake data: U.S. Geological Survey" |
| Authentication | None |
| Environment variables | `PROVIDER_USGS_EARTHQUAKES_ENABLED`, `_FEED`, `_POLL_INTERVAL_SECONDS`, `_TIMEOUT_SECONDS`, `_MAX_RETRIES`, `_RATE_LIMITS` |
| Access model | `open` (no account) |
| Rate limits | No published numeric limit. USGS answers `429 Too Many Requests` when its limit is exceeded, and feeds are cached for 60 seconds, so "checking more frequently will not return new data any faster" ([realtime-feeds list, 2022-01](https://geohazards.usgs.gov/pipermail/realtime-feeds/2022-January/000028.html)). WorldNexus budget: 10 requests a minute, 1,500 a day |
| Polling interval | 5 minutes (feeds update every minute; the `day` feeds cover 24 hours, so nothing is missed) |
| Raw payload retention | Indefinite for now (one GeoJSON feature per record); a retention policy is a Phase 2 roadmap item |
| Source type (ADR-0027) | `primary`: USGS publishes its own seismic network measurements |
| Reviewed by / date | WorldNexus maintainers (Claude, for the project owner), 2026-12-18 |

## Mapping

- One raw record per feature, keyed by the feature `id`, payload stored as published.
  `source_url` is `properties.url` (the USGS event page); `published_at` is `time`,
  `source_updated_at` is `updated` (both epoch milliseconds, converted to UTC).
- `type = earthquake` → `natural-disaster/earthquake`. Other types (quarry blast,
  explosion, ...) are stored but produce no event. `status = deleted` produces no event,
  and an event created earlier from that feature is retracted.
- Severity: only the PAGER `alert` (green/yellow/orange/red → minor/moderate/severe/extreme),
  which is USGS's own impact assessment. Magnitude is the native value with its
  `magType`; it is never turned into a score.
- Location: `[lon, lat, depth km]`, precision `exact`, `elevation_m = -depth × 1000`,
  `place_name` from `place`.
- `felt`, `cdi`, `mmi`, `alert`, `tsunami` and `status` go to `attributes` and are
  returned as `earthquake` by `GET /api/v1/events/{id}`.

## What the values mean

The wording in the web app (`features/events/earthquake.ts`) follows USGS's own pages:

- [Event terms](https://earthquake.usgs.gov/data/comcat/data-eventterms.php): `felt`
  counts "Did You Feel It?" reports; `cdi` is the strongest shaking reported and
  `mmi` the strongest estimated. `tsunami` marks large events in oceanic regions and
  does not say whether there is a tsunami; warnings come from <https://www.tsunami.gov/>.
  Depths of 5, 10 and 33 km are often defaults for a depth the data cannot fix.
- [Magnitude types](https://www.usgs.gov/programs/earthquake-hazards/magnitude-types) and
  [depth zones](https://www.usgs.gov/natural-hazards/earthquake-hazards/science/determining-depth-earthquake)
  (shallow to 70 km, intermediate to 300 km, deep below).
- [PAGER](https://earthquake.usgs.gov/data/pager/onepager.php) covers magnitude 5.5 and
  up worldwide, and smaller earthquakes (from about 3.5 to 4.0) in the US.

## Notes

- Earthquakes outside the United States are generally listed only from about M4.
- One earthquake can carry several network ids (USGS `ids`, e.g. `,ci1,us2,`); they
  are kept as `attributes.cross_reference_ids` (`usgs:<id>`) so the deduplication
  engine can match reports of it under another id
  ([ADR-0021](../decisions/0021-enrichment-and-deduplication.md)).
- Automatic solutions are revised (magnitude, location) and later reviewed; each
  revision changes the record's content hash and updates the event in place.
- **Fixtures:** real responses recorded on 2026-12-20 are replayed by the
  contract tests; a labelled synthetic feed covers hand-written edge cases.
  Record newer ones with `make record-fixtures` (see `apps/api/tests/fixtures/usgs-earthquakes/README.md`).
- **Risk evaluation catalogue:** the FDSN event web service
  (`https://earthquake.usgs.gov/fdsnws/event/1/query`, CSV, M5.5+, 2016–2025) was
  queried once on 2026-12-22 for the risk indicator backtest (ADR-0041). The
  response is stored unchanged (gzipped) in `apps/api/tests/fixtures/risk_eval/`
  with a capture note; it is not polled and not ingested as events.
