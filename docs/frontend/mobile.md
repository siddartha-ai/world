# Mobile companion

`/m` (`apps/web/src/features/mobile`) is WorldNexus for phones: a layout of
its own, not the desktop dashboard made smaller. The decision is
[ADR-0040](../decisions/0040-mobile-companion.md).

On a phone-width screen the desktop shell shows "Open the mobile view" above
the page (dismissible, remembered on the device). Every mobile page has a
desktop-view button in the top bar that opens the matching desktop page.
Nothing redirects on its own.

## Pages

| Path | Page | Data |
|---|---|---|
| `/m` | **Feed**: newest events first, 20 at a time with "Load more". Events from one news article share a card. Time range chips (1H to 30D), "Upcoming" (forecasts and announced warnings, soonest first; `?when=upcoming`) and a Filters panel with categories, severities, region, "Clear filters" and "Save as watchlist" | `GET /api/v1/events` (`sort=newest`, `limit=20`, cursor) |
| `/m/events/:id` | **Event details**: the same detail view as the desktop event page (facts, description, source records, evidence), full width, with Back and a link to the desktop page for related events and analysis | `GET /api/v1/events/{id}` |
| `/m/map` | **Simplified globe** (below) with time range chips, "Center on" a region, the busiest areas and a tapped cluster's events | `GET /api/v1/events/points` |
| `/m/countries` | **Countries** with events in the last 30 days, busiest first, with a name filter | `GET /api/v1/countries/activity` |
| `/m/countries/:code` | **Country intelligence**: event count, last update, events by category, the profile's topic sections (each opens to its five newest events, or says why it is unavailable), a period picker (7, 30, 90 days, a year) and "Watch" | `GET /api/v1/countries/{code}/profile` |
| `/m/saved` | **Saved watchlists** with a "new" count each; opening one opens the feed with its filters | localStorage |
| `/m/alerts` | **Alerts**: watchlists with new events, device notifications, system notifications | `GET /api/v1/events` per watchlist, readiness, providers |
| `/m/search` | **Search**: event titles and descriptions (at least two characters, debounced, `?q=` in the URL) and country names | `GET /api/v1/events?q=`, `GET /api/v1/countries` |

The feed and map use the same URL parameters as the desktop overview
(`cat`, `sev`, `region`, `range`, `country`), so a link or a watchlist means
the same view on both.

## Simplified globe

An SVG orthographic projection drawn with `d3-geo`: Natural Earth land at
1:110m (`world-atlas/land-110m.json`, [natural-earth.md](../data-sources/natural-earth.md)),
a 10° graticule and events grouped into 6° grid cells. Each cluster is a
circle sized by its event count and coloured by its most severe event; the
colour is never the only cue, because the list below the globe names the same
clusters with a severity badge.

- **Turn it** by dragging, with the four arrow buttons, or by picking a region
  under "Center on". It redraws only when turned: there is no animation loop
  and no WebGL, so it works on phones without a GPU driver worth the name.
- **Tap a cluster** (or focus it and press Enter or Space) to list its events.
  "Busiest areas" lists the six largest clusters as buttons, so every cluster
  is reachable without the globe.
- `d3-geo` and the land outline (about 30 kB and 55 kB before compression)
  download only when the map is opened.
- The full 3D globe is on the desktop view ("Open the full 3D globe").

## Watchlists and alerts

- Watchlists are the desktop overview's: the same localStorage key
  (`worldnexus.watchlists.v1`), at most 20, saved on this device only. Save
  one from the feed's Filters panel or with "Watch" on a country (country,
  last 7 days).
- **Alerts** count, for each watchlist, the events matching it that WorldNexus
  first stored (`first_seen_after`) since it was last opened on this device (`worldnexus.watchlist-seen.v1`), or
  since it was saved; at most 20 ("20+") and at most 30 days back. Opening a
  watchlist, or "Mark all as seen", resets its count. Counts refresh every
  five minutes while the app is open, and the bell in the top bar shows how
  many watchlists have news plus any system warnings.
- Counts follow when events arrived, not when they occurred: sources report
  late, GDELT dates every event at 00:00 UTC of its day, and forecasts lie in
  the future. A report of an event that occurred more than two days before the
  watchlist was last opened does not raise an alert.
- **System** alerts are the desktop bell's: API readiness and provider health,
  derived from real state only.

### Device notifications

Optional, off by default. "Turn on notifications" asks the browser for
permission; once granted, a watchlist whose count grows shows a notification
("5 new events in …"). Tapping it opens the alerts page.

- They only arrive **while WorldNexus is open** in a tab. There is no push
  server, so a closed app stays silent; the page says so.
- Notifications are shown through `public/notification-sw.js`, a service
  worker registered for `/m/` only, because Chrome on Android only allows
  notifications from a service worker. It caches nothing, handles no `fetch`
  events and receives no push messages. Unregistering it (browser site
  settings) changes nothing else.
- If permission is blocked, the page says how to allow it; if the browser has
  no Notification API, it says that.
- Browsers only allow notifications over HTTPS or on `localhost`. At a plain
  HTTP address (`make dev-lan`) the page says so; everything else works.

## Performance on lower-powered devices

- Each page is a lazy chunk; the mobile pages share one chunk of about 36 kB
  (before compression) and the globe is a separate one.
- Lists load 20 events at a time and use `content-visibility: auto`, so
  off-screen cards cost nothing to lay out.
- The map asks for at most 1,000 points, or 300 when the browser reports
  Save-Data or two or fewer CPU cores, and says when it shows fewer than
  exist. Clustering keeps it to a few hundred SVG elements.
- Feed and map time windows are fixed when the page opens (refresh with the
  feed's refresh button), so scrolling never refetches pages under the user.
- Spinners animate only when the user's motion preference allows.

Measured on the seeded e2e database with the production build (`vite
preview`), Chromium emulating a Pixel 7 at 6x CPU slowdown on a 1.6 Mbit/s,
150 ms link, cold cache: the feed was visible after about 3.6 s, opening the
map took about 1.2 s more with land drawn, and a frame after each drag step
took 13 ms (median, 33 ms worst of 20). The map page had 227 DOM elements and
no canvas.

## Accessibility

- Touch targets are at least 44 px; the tab bar's links are 56 px tall and
  mark the current page with `aria-current`.
- A skip link, a focusable main region that receives focus on navigation, and
  labelled controls throughout (search box, filters, turn buttons, remove
  buttons named after their watchlist).
- Chips are toggle buttons (`aria-pressed`); the globe's clusters are buttons
  with names such as "12 events near Kyiv".
- Inputs use 16 px text so iOS does not zoom on focus, and `enterkeyhint`
  for the right keyboard action.
- Source text is rendered as text, never as HTML.

## Tests

- `features/mobile/mobile-model.test.ts`: filters, alert windows, seen
  times, notification decisions, clustering, low-power detection and the
  shared local store.
- `features/mobile/mobile-pages.test.tsx`: every page through the mobile
  shell with mocked API responses, including errors and empty states.
- `e2e/tests/mobile.spec.ts`: journey 10 on the seeded stack with Pixel 7
  emulation and touch ([testing.md](../testing.md)).
