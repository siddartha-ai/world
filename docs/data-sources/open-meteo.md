# Open-Meteo weather forecast

| Field | Value |
|---|---|
| Owner / publisher | Open-Meteo (open-meteo.com) |
| Homepage | <https://open-meteo.com/> |
| Endpoint(s) used | `https://api.open-meteo.com/v1/forecast` with `latitude`/`longitude` lists (one request for all places), `daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,snowfall_sum,wind_gusts_10m_max`, `timezone=GMT`, `forecast_days=7` |
| Domain / module | weather data feeding events (`modules/events/connectors/open_meteo.py`), slug `open-meteo` |
| License | Data: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Terms of use | [Terms](https://open-meteo.com/en/terms), [pricing](https://open-meteo.com/en/pricing). Reviewed 2026-12-18 |
| Storage permitted? | Yes, under CC BY 4.0 |
| Redistribution / display permitted? | Yes, with attribution and an indication of changes (CC BY 4.0) |
| Attribution required | Yes, "attribution is a requirement under this licence". WorldNexus shows "Weather data by Open-Meteo.com" with a link and the license |
| Authentication | None on the free API (commercial plans use an API key on another host; not supported yet) |
| Environment variables | `PROVIDER_OPEN_METEO_ENABLED`, `_LOCATIONS` (`name|lat|lon|country;...`, country optional), `_FORECAST_DAYS` (1–16), `_POLL_INTERVAL_SECONDS`, `_TIMEOUT_SECONDS`, `_MAX_RETRIES`, `_RATE_LIMITS` |
| Access model | `open`, **non-commercial use only** on the free API |
| Rate limits | Free tier: under 600 calls a minute, 5,000 an hour, 10,000 a day, 300,000 a month. More than 10 variables or long ranges count as fractional extra calls (6 variables × 7 days is one call). WorldNexus budget: 10 a minute, 100 an hour, 1,000 a day |
| Polling interval | 1 hour (one request per poll, ~24 calls a day) |
| Raw payload retention | Indefinite for now (one record per place-day); a retention policy is a Phase 2 roadmap item |
| Source type (ADR-0027) | `primary`: Open-Meteo publishes its own forecast model output (a forecast, not an observation) |
| Reviewed by / date | WorldNexus maintainers (Claude, for the project owner), 2026-12-18 |

## Terms caveat: non-commercial use

The free API is for non-commercial use: "Private or non-profit websites or apps
that do not have subscriptions or advertising". WorldNexus is open source and
the provider is **disabled by default**. Anyone running WorldNexus with
subscriptions or advertising must buy an Open-Meteo plan before enabling it.

## Mapping

- One raw record per configured place and forecast day, keyed `lat,lon:YYYY-MM-DD`
  (the configured coordinates, 4 decimals). The payload is the provider's response
  for that place with each `daily` array cut to that one day, `generationtime_ms`
  and `timezone_abbreviation` left out (the first changes on every call and would defeat change detection), plus
  `_worldnexus_request` with the configured name and coordinates. `source_url` is
  the single-place request URL that reproduces the data.
- An event is created **only** when Open-Meteo's own daily `weather_code` (WMO code,
  "the most severe weather condition on a given day") is a heavy or violent
  condition: 65 heavy rain, 67 heavy freezing rain, 75 heavy snow fall, 82 violent
  rain showers, 86 heavy snow showers → `weather/heavy-precipitation`; 96 and 99
  thunderstorm with hail → `weather/severe-thunderstorm`. Every other day is stored
  as data and produces no event. WorldNexus applies no thresholds of its own.
- Events are titled "Forecast: ..." and described as model forecasts, not
  observations or official warnings. `occurred_at`/`occurred_until` are the UTC day;
  severity is `unknown`. The country is the configured place's; a place listed without
  one gives events without a country. If a later forecast drops the hazard, the event is retracted.

## Notes

- Codes 96 and 99 are only produced by models with an explicit hail forecast.
- Default places are 17 large cities across all inhabited continents (configuration,
  listed in the connector); set `PROVIDER_OPEN_METEO_LOCATIONS` to choose your own.
- **Fixtures:** real responses recorded on 2026-12-20 are replayed by the
  contract tests; a labelled synthetic response covers hand-written edge cases.
  Record newer ones with `make record-fixtures` (see `apps/api/tests/fixtures/open-meteo/README.md`).
