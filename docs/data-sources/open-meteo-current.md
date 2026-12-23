# Open-Meteo current weather

The same service and terms as the forecast connector
([open-meteo.md](open-meteo.md)), a separate provider because it feeds the
globe's live layers instead of events and can be switched on by itself.

| Field | Value |
|---|---|
| Owner / publisher | Open-Meteo (open-meteo.com) |
| Homepage | <https://open-meteo.com/> |
| Endpoint(s) used | `https://api.open-meteo.com/v1/forecast` with `latitude`/`longitude` lists and `current=temperature_2m,weather_code,is_day` |
| Domain / module | live layers (`modules/live/connectors/open_meteo_current.py`), slug `open-meteo-current` |
| License | Data: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Terms of use | [Terms](https://open-meteo.com/en/terms), [pricing](https://open-meteo.com/en/pricing). Reviewed 2026-12-23 |
| Storage permitted? | Yes, under CC BY 4.0 |
| Redistribution / display permitted? | Yes, with attribution and an indication of changes |
| Attribution required | Yes. The globe's key links "Open-Meteo.com"; the API carries the full text and the license |
| Authentication | None on the free API |
| Environment variables | `PROVIDER_OPEN_METEO_CURRENT_ENABLED`, `_POLL_INTERVAL_SECONDS`, `_TIMEOUT_SECONDS`, `_MAX_RETRIES`, `_RATE_LIMITS` |
| Access model | `open`, **non-commercial use only** on the free API |
| Rate limits | Free tier: under 600 calls a minute, 5,000 an hour, 10,000 a day, 300,000 a month. Each place may count as a call, so 42 cities every 30 minutes can be about 2,000 calls a day |
| Polling interval | 30 minutes |
| Raw payload retention | None: only the latest values are kept, in Redis, and they expire |
| Source type (ADR-0027) | `primary`: Open-Meteo publishes its own model output |
| Reviewed by / date | WorldNexus maintainers (Claude, for the project owner), 2026-12-23 |

## Terms caveat: non-commercial use

As for the forecast connector: anyone running WorldNexus with subscriptions or
advertising must buy an Open-Meteo plan before enabling it.

## Mapping

Temperature (°C) and the WMO weather code become a line under the city's name,
such as "12°C, Overcast". The globe rounds the temperature to whole degrees. The
42 cities are a fixed list in the connector.

## Notes

- The values come from weather models, not from a thermometer in the city.
- **Fixture:** no real response is recorded yet. The recording attempts on
  2026-12-23 were refused with `429` (the daily limit, on a shared address), so
  the tests use answers labelled synthetic. Record one with `make record-fixtures`.
