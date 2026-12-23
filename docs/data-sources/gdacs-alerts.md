# GDACS disaster alerts

| Field | Value |
|---|---|
| Owner / publisher | Global Disaster Alert and Coordination System (GDACS), a cooperation of the United Nations and the European Commission; run by the Commission's Joint Research Centre |
| Homepage | <https://www.gdacs.org/> |
| Endpoint(s) used | `https://www.gdacs.org/xml/rss.xml` (RSS 2.0 with GDACS fields) |
| Domain / module | events (`modules/events/connectors/gdacs_alerts.py`), slug `gdacs-alerts` |
| License | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): each item says "European Union (CC BY 4.0), reuse is allowed, provided appropriate credit to GDACS is given". The feed's header says "public domain"; WorldNexus follows the stricter of the two |
| Terms of use | <https://www.gdacs.org/About/termofuse.aspx>, reviewed 2026-12-23: information is provided "as is", without liability, is "purely indicative and should not be used for any decision making". The page itself has no licence text; the licence is the one in the feed |
| Storage permitted? | Yes, with credit |
| Redistribution / display permitted? | Yes, with credit |
| Attribution required | "Disaster alerts: GDACS, © European Union" with a link, shown wherever the events are |
| Authentication | None |
| Environment variables | `PROVIDER_GDACS_ALERTS_ENABLED`, `_POLL_INTERVAL_SECONDS`, `_TIMEOUT_SECONDS`, `_MAX_RETRIES`, `_RATE_LIMITS` |
| Access model | `open` |
| Rate limits | None published. WorldNexus budget: 5 requests a minute, 300 a day (a run is one request of under 1 MB) |
| Polling interval | 10 minutes |
| Raw payload retention | Indefinite for now, one feed item per record, without its links to maps and reports |
| Source type (ADR-0027) | `official` |
| Reviewed by / date | WorldNexus maintainers (Claude, for the project owner), 2026-12-23 |

## Mapping

| GDACS type | Category |
|---|---|
| `TC` tropical cyclone | `weather/tropical-cyclone` |
| `FL` flood | `natural-disaster/flood` |
| `DR` drought | `natural-disaster/drought` |
| `WF` forest fire | `natural-disaster/wildfire` |
| `VO` volcano | `natural-disaster/volcanic-eruption` |
| `TS` tsunami | `natural-disaster/tsunami` |
| `EQ` earthquake, anything else | Stored, no event. [USGS](usgs-earthquakes.md) has these earthquakes with a better place and time, and each would be counted twice |

- **Severity** is GDACS's alert level, its own estimate of the humanitarian
  impact: green → minor, orange → severe, red → extreme. The measurement behind it
  (wind speed, burnt or affected area) is the native value.
- **Time:** `occurred_at` is `fromdate`; for everything but cyclones only the day
  is meaningful (`occurred_at_precision: day`). `todate` is the last observation,
  not an end, and is kept as `last_observed_at`.
- **Status:** `resolved` once GDACS says that an event is no longer current.
  Droughts are the exception: GDACS lists droughts it calls "on going" as not
  current, so for them the field says nothing and they stay `active`.
- **Place:** the middle of the affected area, with `city` precision for fires and
  volcanoes and `region` for the rest. The country is set only when GDACS names one.

## Notes

- Green alerts are most of the feed: 229 of 234 items on 2026-12-23, nearly all
  forest fires.
- The number of items varies between two requests a few seconds apart (234 and 189
  on 2026-12-23), so an item that is missing from one answer is not taken as over.
- Forest fires come from satellite hot spots; the date is that of detection.
