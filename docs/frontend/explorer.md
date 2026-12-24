# Live Intelligence (event explorer) and event pages

`/live` (`features/explorer/explorer-page.tsx`) searches every stored event;
`/events/:eventId` (`event-page.tsx`) shows one event in full.

## Explorer

- **Everything happens in the API.** Search (`q`, case-insensitive substring
  of title or description, at least two characters), category or
  subcategory, severity, source, country and date range are sent to
  `GET /api/v1/events`; the browser never filters or sorts results itself.
- **URL-driven.** `?q=`, `cat=` (repeatable), `sev=`, `src=`, `from=`/`to=`
  (`YYYY-MM-DD`, inclusive days in UTC) and `sort=oldest`. Without dates the
  shell's time range applies; the country comes from the shell's selector.
  Any search can be bookmarked or shared.
- **Upcoming events** (forecasts, warnings that start later) are left out until
  "Include upcoming" is pressed (`?upcoming=1`), so the newest rows are things that
  happened. A text search or dates always include them.
- **Sorting** is by occurrence time, newest or oldest first (the Sort select
  or the table's "Occurred" header).
- **Cursor pagination.** "Load more" fetches the next page with the API's
  opaque cursor, so results stay consistent while new events arrive.
- **Filter options** come from the API: the taxonomy
  (`/events/categories`) and the sources that reported at least one event
  (`/events/sources`).
- Active filters are listed as removable chips; "Clear all filters" resets them.
- Global search (Ctrl+K / ⌘K) offers "Search events for …", which opens the
  explorer with that query and the current global filters.

## Event page

- The full record from `GET /api/v1/events/{id}`: category, severity (with
  the source's own measure), times, location and precision, country and how
  it was derived, confidence, evidence links and every source record with
  license, attribution and a direct link to the original.
- **About this earthquake** (`earthquake`, USGS events): magnitude and how it was
  measured, depth, felt reports, shaking, expected harm (PAGER), tsunami flag and
  review status in plain words, with the reason where USGS gives no value. The
  nearest city is measured in the browser from the globe's city list
  (`lib/places.ts`, towns of 1,000 people or more).
- **Unrated and unplaced events**: without a severity level the page says "Not
  rated by the source". Without a country it says "None: this point is at sea"
  when an exact point is more than about 25 km from land, else "Not named by the
  source". This never sets the event's country.
- **News headline**: when the source lists the article an event was coded from
  (`article`, GDELT events), its headline is the event's heading here and in the
  event lists, with the publisher and a "Read the full article" link. The
  source's own coding ("Fight in …") is shown under it with a note that it is
  automatic and can be wrong. News events without a headline still get the
  publisher and the link.
- **Videos**: links to videos embedded in the event's source article
  (`article_videos`, GDELT events only) and, for every event, Google Videos and
  YouTube searches for its headline, or its title and date. The wording keeps the two apart, and
  says that neither is confirmed footage. Links only: nothing is embedded.
- **Copy link** puts the page's URL on the clipboard; **Show on globe** opens
  the overview with the event selected.
- **Other reports of this event**: `GET /api/v1/events/{id}/related`, the
  other members of the event's deduplication group (ADR-0021).
- **Evidence and verification** and **Related events** (correlations) reuse
  the analysis features' panels; they show their own empty or error states
  if those services have nothing yet.
- Links from sources are rendered only if they are http(s) (`safeExternalUrl`).
