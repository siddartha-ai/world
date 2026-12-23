# US National Weather Service alerts

| Field | Value |
|---|---|
| Owner / publisher | National Weather Service (NWS), National Oceanic and Atmospheric Administration |
| Homepage | <https://www.weather.gov/> |
| Endpoint(s) used | `https://api.weather.gov/alerts/active` ([documentation](https://www.weather.gov/documentation/services-web-api)) |
| Domain / module | events (`modules/events/connectors/nws_alerts.py`), slug `nws-alerts` |
| License | Public domain (US Government work) |
| Terms of use | <https://www.weather.gov/disclaimer>, reviewed 2026-12-23: free to use; do not claim ownership, imply endorsement or present changed content as official |
| Storage permitted? | Yes |
| Redistribution / display permitted? | Yes |
| Attribution required | Requested, not required. WorldNexus shows "Weather alerts: U.S. National Weather Service" |
| Authentication | None. A `User-Agent` that names the application is required |
| Environment variables | `PROVIDER_NWS_ALERTS_ENABLED`, `_INCLUDE_SEVERE` (default false), `_POLL_INTERVAL_SECONDS`, `_TIMEOUT_SECONDS`, `_MAX_RETRIES`, `_RATE_LIMITS` |
| Access model | `open` |
| Rate limits | Not published ("generous for typical use"). WorldNexus budget: 10 requests a minute, 1,500 a day (a run is one request) |
| Polling interval | 5 minutes |
| Raw payload retention | Indefinite for now, one hazard per record with its current alerts as published |
| Source type (ADR-0027) | `official` |
| Reviewed by / date | WorldNexus maintainers (Claude, for the project owner), 2026-12-23 |

## Mapping

- **Which alerts:** `status=actual`, new or updated, of CAP severity `Extreme`. With
  `INCLUDE_SEVERE=true` also `Severe`: on 2026-12-23 that was 317 alerts instead of 21.
- **One event per hazard.** NWS sends a new alert for every update and group of
  zones. They share a VTEC event (office, phenomenon, warning or watch, number),
  which with the year is the record's key, for example `KILM.MA.W.0104.2026`.
  Tornado and severe thunderstorm watches are numbered nationally, so one watch
  issued by several offices is one event. Alerts without VTEC stand alone.
- **Category** from the VTEC phenomenon: tornado, severe thunderstorm, hurricane and
  tropical storm, winter storm, extreme cold and heat, flood. Others are `weather`
  without a subcategory.
- **Severity** is the alert's own CAP severity, the scale WorldNexus uses.
- **Time:** from the hazard's onset, which may lie ahead, to its end. A warning
  "until further notice" has no end.
- **Place:** the middle of the alert's polygon, `region` precision. Most alerts name
  zones and carry no polygon; those events have **no location** and are not on the
  globe. Their areas are in the title and attributes.

## Limits

- United States, its territories and coastal waters only.
- An alert that is cancelled early leaves the active list; its event keeps the end
  that was announced. **WorldNexus is not a warning service: for decisions about
  safety use the weather service itself.**
- While a hazard is under way NWS moves the onset to the latest update, and the
  event's start moves with it.
- VTEC numbers restart each year, so a hazard in force at New Year gets a second
  event.
