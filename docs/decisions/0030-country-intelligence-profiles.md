# ADR-0030: Country intelligence profiles

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

The project owner asked for a profile of every country, keyed by ISO country
codes, with an overview, recent events, natural disaster activity, weather,
financial and economic indicators, cybersecurity advisories, technology,
energy, a historical timeline and related countries and organizations; a
country comparison; a geographic country selector; source attribution and
last-updated times on all data; no political stability or security scores;
and "unavailable" rather than an estimate when data is missing. API endpoints,
frontend pages and tests for country filtering and aggregation were required.

What WorldNexus stores today: canonical events, each placed in countries by
enrichment (`events_event_enrichment.country_codes`, ADR-0021) and linked to
the source records it came from; the ISO 3166-1 country list (`geo_country`).
It does not store economic indicator series, weather observations or
forecasts, national cyber advisories, population or other reference
statistics. ADR-0029 (globe, pending in another pull request) adds a general
events read API.

## Decision

1. **Profiles are a read-only aggregation in the `analysis` module**
   (`analysis/country_profile.py`, `analysis/country_router.py`). It reads
   events, geo and sources only through their public `__init__` functions
   (new: `events.country_*`, `geo.get_country`, `geo.countries_by_alpha2`).
   SQL lives in a new `events/country_repository.py`. No new table, migration,
   dependency or process.
2. **An event belongs to a country** when enrichment placed it there
   (`country_codes` contains the code; GIN-indexed). Retracted events are left
   out. The window is by occurrence time, 1 to 365 days (default 30).
3. **Sections are category filters over those events.** Each section reports
   `available` (events found), `no_events` (the category exists in the store
   but not for this country in the window) or `unavailable` (no connected
   source has produced that category at all), plus a fixed note saying what
   is *not* covered (for example "economic indicator series have no connected
   source yet"). Every listed event carries up to three source attributions
   (name, URL if http(s), attribution, license, published and retrieved times)
   and its own last-seen time; each section and the overview carry a
   last-updated time.
4. **No scores.** The overview lists counts by category, first event and last
   update, and a fixed list of facts WorldNexus has no source for, including
   "Political stability, risk or security scores: WorldNexus does not produce
   them."
5. **Related countries and organizations are co-occurrence counts**: other
   countries and organization names in the same events, labelled as
   co-occurrence that says nothing about how they are related.
6. **The geographic selector draws no basemap.** `/countries/activity`
   returns, per primary country, the event count and the mean of its events'
   usable point locations; the page plots those on an equirectangular SVG with
   a graticule, next to a searchable list of every ISO country. This avoids a
   new boundary dataset and its license; the globe (ADR-0029) remains the map.
   *Amended 2026-12-24: the map now draws Natural Earth land at 1:110m behind the
   dots, because positions were unreadable without it. The dataset was already in
   the app for the mobile globe (ADR-0040), so nothing new is licensed or loaded
   on other pages.*
7. **Comparison is client-side**: the compare page fetches up to four
   profiles in parallel and tabulates counts and section statuses.
8. Routes: `GET /api/v1/countries/{code}/profile?days=` (alpha-2 or alpha-3,
   404 `country_not_found`) and `GET /api/v1/countries/activity?days=`.
   Pages: `/countries`, `/countries/:code`, `/countries/compare?codes=`.

## Consequences

- Profiles fill in as providers are connected; nothing is estimated in the
  meantime, so most sections show "unavailable" or "no events" today.
- Country placement is only as good as enrichment's country resolution; events
  without a resolved country never appear in a profile.
- The activity map position is an average of event locations, not a country
  shape or capital; the page says so.
- A later public API (Prompt 23) may add `GET /countries/{code}`; the profile
  stays a sub-resource.

## Alternatives considered

- **A `countries` module with its own tables** (snapshots of indicators,
  cached profiles): rejected; there is no indicator source to store and
  profiles are cheap to compute from indexed columns.
- **Natural Earth boundaries for a choropleth selector**: deferred to the globe
  work (ADR-0029), which documents that dataset.
- **Composite "risk" or "stability" indexes**: rejected by the requirement and
  by ADR-0010; they would be invented values.
