# NOAA aurora forecast (OVATION)

| Field | Value |
|---|---|
| Owner / publisher | NOAA Space Weather Prediction Center (SWPC), U.S. National Weather Service |
| Homepage | <https://www.spaceweather.gov/> |
| Endpoint(s) used | `https://services.swpc.noaa.gov/json/ovation_aurora_latest.json` |
| Domain / module | live layers (`modules/live/connectors/noaa_aurora.py`), slug `noaa-aurora` |
| License | Public domain: National Weather Service information is "in the public domain, unless specifically noted otherwise" ([disclaimer](https://www.weather.gov/disclaimer)) |
| Terms of use | [NWS disclaimer](https://www.weather.gov/disclaimer): do not claim it as your own, do not imply endorsement, do not present modified data as official. Reviewed 2026-12-23 |
| Storage permitted? | Yes (public domain) |
| Redistribution / display permitted? | Yes |
| Attribution required | Not required. WorldNexus shows "Aurora forecast: NOAA Space Weather Prediction Center" |
| Authentication | None |
| Environment variables | `PROVIDER_NOAA_AURORA_ENABLED`, `_POLL_INTERVAL_SECONDS`, `_TIMEOUT_SECONDS`, `_MAX_RETRIES`, `_RATE_LIMITS` |
| Access model | `open` (no account) |
| Rate limits | None published. WorldNexus budget: 4 requests a minute, 300 a day |
| Polling interval | 10 minutes |
| Raw payload retention | None: only the latest forecast is kept, in Redis, and it expires |
| Source type (ADR-0027) | `official`: a U.S. Government agency's own forecast |
| Reviewed by / date | WorldNexus maintainers (Claude, for the project owner), 2026-12-23 |

## Mapping

The file has one value from 0 to 100 for every whole degree of longitude (0 to
359 east) and latitude (90 south to 90 north), with the time of the solar wind
observation and the time the forecast is for. The values are kept as published
and reordered into rows. The globe draws them as green light turning orange.

## Notes

- It is a **forecast** for the next 30 to 90 minutes, not an observation, and is
  labelled with the time it is for.
- An aurora is not visible in daylight. The globe draws the daylight part of the
  forecast faintly instead of hiding it.
- NOAA does not state how often the file is updated.
- **Fixture:** a real response recorded on 2026-12-23
  (`apps/api/tests/fixtures/noaa-aurora/README.md`).
