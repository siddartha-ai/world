# Country intelligence profiles

Decision: [ADR-0030](../decisions/0030-country-intelligence-profiles.md).

A profile says what stored, sourced events tell us about one ISO 3166-1
country over a window (7, 30, 90 or 365 days; the API accepts 1–365). It never
shows a score, rating or estimate.

## API

| Endpoint | Returns |
|---|---|
| `GET /api/v1/countries/{code}/profile?days=30` | `CountryProfile`: country, window, overview, sections, daily timeline, related countries and organizations. `code` is alpha-2 or alpha-3; unknown codes return 404 `country_not_found`. |
| `GET /api/v1/countries/activity?days=30` | Countries with events in the window: count, last seen, and the mean of their events' point locations (null when none are precise). Feeds the selector map. |

## How a profile is built

- **Membership**: an event is in a country when enrichment's `country_codes`
  contains it (ADR-0021). Retracted events are excluded; the window is by
  `occurred_at`.
- **Overview**: total events, counts by category, first event and last update
  in the window, and a fixed list of facts with no source (reference
  statistics; scores, which WorldNexus does not produce).
- **Sections**: recent (all categories), natural disasters, weather, finance,
  cybersecurity, technology, energy. Each has a status:

  | Status | Meaning |
  |---|---|
  | `available` | Events found; the newest 8 are listed with up to 3 sources each. |
  | `no_events` | Sources produce this category, but none in this country and window. |
  | `unavailable` | No connected source has produced this category yet. |

  Each section has a note on what it does not cover (for example, weather
  forecasts and economic indicator series are not stored).
- **Attribution**: every listed event shows source name, a link (http/https
  only), attribution and license text from the source registry, published and
  retrieved times, and the event's last-seen time.
- **Timeline**: one entry per UTC day in the window, zero days included, with
  per-category counts.
- **Related**: other countries and organization names appearing in the same
  events, with counts (capped at 25). Co-occurrence only.

## Pages

- `/countries`: activity map (SVG on Natural Earth land; dots at the mean event location,
  sized by count, keyboard reachable) and a searchable list of every country,
  with checkboxes to compare up to four.
- `/countries/:code`: the profile, with evidence and correlation drawers on each
  event.
- `/countries/compare?codes=JP,IN&days=30`: a table of counts, last updates and
  section statuses.

## Tests

- `apps/api/tests/integration/db/test_country_profiles.py`: country filtering,
  window, statuses, sources, timeline, related countries and organizations,
  activity, 404 and validation.
- `apps/api/tests/unit/analysis/test_country_profile.py`: window clamping,
  timeline gaps, section status.
- `apps/web/src/features/countries/countries.test.tsx`: selector, search,
  compare navigation, profile sections and unsafe links, comparison table.
