# ADR-0040: Mobile companion experience

- **Status:** Accepted
- **Date:** 2026-12-22
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

Playbook Prompt 33 asked for a mobile-first companion: an event feed, a
simplified globe, country intelligence, saved watchlists, event details,
notifications and search, optimised for lower-powered devices, and explicitly
"not simply the desktop dashboard shrunk".

What existed: the desktop shell already collapses to a drawer on phones, but
every page is built for wide screens (a WebGL globe with a 1.4 MB library,
multi-panel dashboards, data tables). Watchlists existed only on the desktop
overview, in localStorage, and notifications covered API and provider health
only. There are no user accounts and no push infrastructure.

## Decision

1. **A separate layout under `/m`.** `features/mobile` has its own
   `MobileShell` (top bar with alerts and a desktop-view link, a bottom tab bar
   with Feed, Map, Countries, Saved and Search) and its own pages, lazy-loaded
   like every other page. Pages reuse the existing API hooks, the event detail
   view and the design tokens, but not the desktop layouts. The desktop shell
   shows a dismissible "Open the mobile view" line on phone-width screens
   (CSS only); every mobile page links back to the matching desktop page.
   Nothing redirects automatically: the user chooses.
2. **The simplified globe is SVG, drawn with `d3-geo`.** An orthographic
   projection of Natural Earth land at 1:110m (`world-atlas/land-110m.json`,
   same dataset and licence as the 3D globe) with events grouped into 6° grid
   cells, so a phone draws a few hundred elements at most. It redraws only
   when dragged or turned with buttons: no WebGL, no animation loop. Every
   cluster is a keyboard-reachable button and the same clusters are listed
   below the globe. The full 3D globe stays one link away on the desktop view.
   `d3-geo` 3.1.2 (ISC) becomes a direct dependency: it was already in the
   lockfile through `globe.gl`, it is about 30 kB, and it does correct
   hemisphere clipping, which a hand-written projection would get wrong at the
   horizon. It is loaded only with the map page.
3. **Watchlists stay on the device, shared with the desktop.** The mobile
   pages use the same localStorage key and query format as the desktop
   overview (`worldnexus.watchlists.v1`: `cat`, `sev`, `region`, `range`,
   `country`). A small `createLocalStore` helper (`src/lib/local-store.ts`)
   makes every component that reads a stored value re-render when another one
   writes it, including in other tabs.
4. **Notifications are computed in the browser.** For each watchlist the app
   asks `GET /api/v1/events` for the newest matching events since it was last
   opened on this device (at most 20, at most 30 days back), every five
   minutes while the app is open. System notifications (API readiness,
   provider health) are the same as the desktop bell's. Device notifications
   are optional: after the user turns them on and grants permission, a growing
   count shows a notification through `public/notification-sw.js`, a service
   worker registered for `/m/` only whose sole job is to display notifications
   and open the alerts page when one is tapped (some mobile browsers only
   allow notifications from a service worker). It caches nothing, handles no
   `fetch` events and receives no push messages. The page says plainly that a
   closed app gets nothing.
5. **Lower-powered devices.** Pages load 20 events at a time; long lists use
   `content-visibility: auto`; the map asks for at most 1,000 points, or 300
   when the browser reports Save-Data or two or fewer CPU cores; nothing
   animates unless the user's motion preference allows it; touch targets are
   at least 44 px.

## Consequences

- One more direct runtime dependency (`d3-geo`) and one service worker file.
  The worker is a new browser-side process: it is served with the SPA's
  `no-cache` header by Caddy and allowed by the existing `worker-src 'self'`.
- Alerts are only as fresh as the last time the app was open, and they count
  events by when they were first stored (`first_seen_after`), leaving out those
  that occurred more than two days before the last look. (Until 2026-12-22 they
  counted by occurrence time, which missed GDELT events, dated 00:00 UTC of
  their day, and kept forecasts "new" forever.) Real push notifications
  need accounts and server-side watchlists; that is not built.
- Watchlists do not follow the user to another browser or device.
- Measured on the seeded e2e database with Chromium at 6x CPU slowdown and a
  1.6 Mbit/s, 150 ms link: the feed renders in about 3.6 s from a cold cache;
  opening the map adds about 1.2 s; a drag frame takes about 13 ms (median).
  Details in [mobile.md](../frontend/mobile.md).

## Alternatives considered

- **Make the desktop pages responsive only.** Rejected by the prompt, and the
  desktop overview's WebGL globe and multi-panel layout are too heavy for
  low-end phones however they are arranged.
- **A native app or a separate PWA build.** A second codebase or build for
  the same features; the web app already reaches phones (`make dev-lan`).
- **Canvas 2D globe.** Faster for tens of thousands of points, but clusters
  would need a separate accessible layer; SVG gives focusable, labelled
  clusters for free at the sizes this page draws.
- **Web Push.** Needs a push service, VAPID keys, subscriptions stored per
  user and accounts; out of scope until accounts exist.
