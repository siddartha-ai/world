# ADR-0043: Live layers on the globe

- **Status:** Accepted
- **Date:** 2026-12-23
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

The project owner asked for the aurora, the space station's path and city
weather on the globe. None of them is an event: they have no start, place and
source record to store, only a current state that replaces the previous one.
The rules still hold: no invented data, reviewed sources, no request to a third
party from the browser or from an API request.

## Decision

1. **A module of its own, `modules/live`.** It has three providers on the
   existing framework (ADR-0019): `noaa-aurora`, `nasa-iss` and
   `open-meteo-current`. They register like any provider and are off by default.
2. **Snapshots in Redis, no table.** Each poll replaces the last normalized
   snapshot, which expires when it is too old to show. Nothing is written to
   PostgreSQL and nothing feeds the event pipeline.
3. **Polled in the background only.** One beat entry, `live:refresh`, runs every
   minute when a live provider is enabled and polls those that are due. A failed
   poll keeps the last snapshot until it expires.
4. **An API that says what it does not have.** `GET /api/v1/live/aurora`,
   `/live/station` and `/live/weather` answer `available`, `waiting` (enabled,
   nothing recent) or `disabled`, always with the credit. The web app shows the
   reason instead of the layer.
5. **The station's path from NASA's own trajectory file**, converted by
   about 100 lines of our own code, instead of orbital elements and an SGP4
   dependency.
6. **Drawn for now only.** Historical Replay has no live layers, because past
   snapshots are not kept. Switches on the globe turn each layer off, remembered
   in the browser; a layer that is off is not fetched.

## Alternatives considered

- **Storing them as events:** would fill the event list with things that are not
  events, and count them in statistics and risk indicators.
- **Fetching from the browser:** no server work, but sends every visitor's
  address to third parties, breaks the content security policy and multiplies
  requests by the number of visitors.
- **CelesTrak orbital elements:** need an SGP4 library and a further terms
  review, for a less direct source than NASA.

## Consequences

- No migration and no new dependency.
- Losing Redis loses only what the next poll brings back.
- Replaying past auroras or weather would need a stored history and a new
  decision.
