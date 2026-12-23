# Domain pages

`/geopolitics`, `/finance`, `/cyber`, `/climate`, `/maritime`,
`/infrastructure` and `/technology` share one page, `DomainPage` in
`apps/web/src/features/domains/`
([ADR-0044](../decisions/0044-news-headlines-and-domain-pages.md)).
`config.ts` holds what differs: the headlines' topic, the event feeds, the
providers behind the page and what is not connected.

| Region | Data | Notes |
|---|---|---|
| Tiles | `/headlines/stats`, `/events/stats` | Headlines, outlets, reported events, newest headline |
| Headlines | `/headlines` | Newest first, 20 a page, word search. Each row links to the outlet and shows the country names, the number of articles with that headline and the word it is listed for |
| Event feeds | `/events` | Always shown on Geopolitics, Cyber and Climate. The other pages have no event source yet and show a feed only if events exist, for example from a plugin |
| Headlines over time | `/headlines/stats` | Bars, and the same numbers in a table |
| Countries mentioned most | `/headlines/stats` | Choosing one sets the global country filter |
| Sources for this page | `/providers` | Health, or the `.env` setting that turns a source on |

- The global time range and country apply, with two exceptions that always show
  the newest entries: "Known exploited vulnerabilities", which changes every few
  days, and "Cyclones, floods and droughts", which last for weeks or months.
- Climate & Disasters draws on GDACS, USGS, the US National Weather Service and
  Open-Meteo; Cyber Intelligence on CISA and the National Vulnerability Database.
- `?event=<id>` opens the event drawer, so a view can be shared.
- "Show on the globe" opens the Global Overview with the page's categories. It is
  offered only when the range has events.
- Every region loads and fails on its own.
- The headline hooks and components are in `features/news`.

**Adding a feed:** add it to the domain's `feeds`, and its provider's slug to
`providers`, in `config.ts`.
