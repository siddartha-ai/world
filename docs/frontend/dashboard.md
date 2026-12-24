# Global Overview dashboard

The landing page (`/`, `features/overview`). It is built so that every
number and list comes from a real API response, and one failing query or
provider never blanks the page.

## Layout

| Region | Content | Data |
|---|---|---|
| Top bar (shell) | Search, country, time range, notifications | `useGlobalFilters()` (`?range`, `?country`) |
| Toolbar | Region preset, globe/list toggle; category chips below `xl` | URL (`?region`, `?view`, `?cat`) |
| Left rail (`xl`) | Intelligence categories with counts; plugin layers (only when a plugin contributes one; choosing one sets `?cat` and `?sev`, [plugins](../plugins/README.md)); saved watchlists | `GET /api/v1/events/stats` `by_category`; `GET /api/v1/plugins/layers`; `localStorage` |
| Centre | Four headline counts, the globe (or list), the timeline | `/events/stats`, `/events/points` |
| Right rail | Latest events, earthquake updates, weather highlights, intelligence briefings, data sources | `/events` ×3, `/analysis/briefing`, `/providers` |
| Status bar | Counts, legend, attribution, last update, refresh | `/events/points` |

Below `xl` the rails stack under the globe (feeds in two columns on tablets,
one on phones); watchlists come last.

## Headline counts (`GET /api/v1/events/stats`)

| Tile | Definition |
|---|---|
| Events detected | Events (active or resolved) that occurred in the window and match the filters |
| Earthquakes monitored | Of those, events in the `earthquake` subcategory |
| Active weather alerts | Active `weather` events whose period has not ended (`occurred_until`, or `occurred_at` when there is no end), forecasts included; the time window does not apply, other filters do |
| Countries represented | Distinct countries enrichment resolved for those events (ADR-0021) |

The same call returns events per category, per source (with the latest time
each source saw one of them) and a timeline of about 48 buckets (5 minutes to
7 days each) with empty buckets included. Nothing is estimated.

## Timeline filter

Bars are buttons. Clicking one sets `?from=…&to=…`, which narrows the globe,
counts and feeds to that slice; the timeline itself keeps showing the whole
range so the slice stays in context. "Show whole range" clears it.

## Resilience

- "Latest events" ends now, so forecasts appear only under weather highlights.
  Events coded from the same news article share one row.
- A 429 from the API is retried after its `Retry-After`; other 4xx answers are not.
- Each feed and the stats are separate queries with their own skeleton,
  empty and error state (with Retry and the request ID). If one fails the
  others still render; a feed that fails after loading keeps its last data
  and says "Not refreshed".
- The **Data sources** card lists enabled providers with their health,
  events contributed in view and last successful fetch, so a provider that is
  down is visible while the rest keeps working.
- Everything refreshes every 60 s; the refresh button re-fetches all event data.

## Honest gaps

- **Intelligence briefings** list stored facts in a stated order; they are not
  an assessment, and a model writes a summary only when one is configured
  ([briefings](../architecture/briefings.md)).
- **Watchlists** are saved in this browser only (`worldnexus.watchlists.v1`),
  keep only filter parameters, and do not raise alerts. Server-side
  watchlists need accounts.
