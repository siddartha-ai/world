# WorldNexus design system

| | |
|---|---|
| Status | Implemented (Phase 1) |
| Code | `apps/web/src/styles/`, `apps/web/src/components/ui/`, `apps/web/src/components/severity.tsx`, `apps/web/src/lib/` |
| Decision | [ADR-0022](../decisions/0022-frontend-design-system.md) |

WorldNexus is a command center for global events. The interface is a
working tool that people read for long stretches, often under pressure. Every
choice below serves that: dark surfaces that recede, one restrained accent,
dense but legible data, color that carries meaning only where it must, and
no decoration.

## 1. Principles

1. **Data first, chrome last.** Surfaces, borders and labels are quiet so the
   data is the brightest thing on screen.
2. **Dense, not cramped.** 14 px body text, 12–13 px for data and labels,
   32 px rows and controls. Use whitespace to group, not to fill.
3. **Color has a job.** The accent marks interaction. Status colors mark
   application state. Severity colors mark event severity. Chart colors mark
   series identity. Nothing else is colored.
4. **Never color alone.** Every colored meaning also has text, an icon or a
   shape (severity meter, status icon, legend label).
5. **Flat and square.** Borders separate; shadows only lift floating layers
   (tooltips, dialogs, drawers). Corners are 2–6 px. No gradients, no
   glassmorphism, no decorative illustrations.
6. **Motion only explains change.** Overlays fade or slide in 100–180 ms;
   nothing loops except loading indicators. `prefers-reduced-motion`
   switches all of it off.
7. **Honest states.** A region shows real data, a loading state, an empty
   state or an error, never sample data that makes it look operational
   ([ADR-0010](../decisions/0010-data-provenance.md)).
8. **Keyboard and screen reader first-class.** Every action is reachable by
   keyboard with a visible focus ring; every region has an accessible name.

## 2. Where things live

```
apps/web/
  components.json              shadcn CLI configuration
  src/styles/tokens.css        theme tokens (colors, elevation), dark + light
  src/styles/globals.css       Tailwind entry: token mapping, type scale, radii,
                               motion, type roles, focus ring, base styles
  src/lib/utils.ts             cn(): class joining with Tailwind conflict resolution
  src/lib/severity.ts          severity scale: levels, labels, ranks
  src/lib/sort.ts              stable sorting helpers used by DataTable
  src/components/ui/           domain-free primitives (button, badge, card, tooltip,
                               dialog, drawer, popover, dropdown-menu, data-table,
                               skeleton, spinner, states, kbd)
  src/components/severity.tsx  SeverityBadge, SeverityMeter (shared composite)
  tests/design-tokens.test.ts  WCAG contrast checks for every token pairing
```

Import with the `@/` alias: `import { Button } from "@/components/ui/button"`.

## 3. Themes and tokens

Tokens are CSS custom properties in `tokens.css`, one block per theme.
`globals.css` maps them to Tailwind utilities, so you write `bg-surface-2`,
`text-foreground-muted`, `border-border-subtle`. **Tailwind's default color
palette is removed**: `bg-blue-500` produces no style. Do not use arbitrary
color values (`bg-[#123456]`) or inline colors; add a token if one is truly
missing, with a contrast test.

**Dark is the default.** The light theme applies under
`<html data-theme="light">` and uses the same token names. Both themes are
held to the same contrast tests.

### Surfaces and borders

| Token / utility | Dark | Light | Use |
|---|---|---|---|
| `background` | `#080c14` | `#eef1f5` | Page canvas, behind everything |
| `surface-1` | `#0d121c` | `#f7f8fa` | App chrome (header, side panels), table body |
| `surface-2` | `#121926` | `#ffffff` | Cards, table header, raised sections |
| `surface-3` | `#18202f` | `#e8ecf2` | Hover, secondary buttons, inputs, neutral badges |
| `overlay` | `#141b29` | `#ffffff` | Tooltips, dialogs, drawers |
| `scrim` | navy at 72 % | navy at 45 % | Behind modal layers |
| `border-subtle` | `#1b2332` | `#e1e6ed` | Dividers inside a card or table |
| `border` | `#253043` | `#ccd4df` | Component edges (default border color) |
| `border-strong` | `#36425a` | `#a7b2c2` | Hover edges, emphasis |

Nest surfaces in order: canvas → `surface-1` → `surface-2` → `surface-3`.
A card on a card is a smell; use a divider instead.

### Text

| Token | Dark | Light | Use |
|---|---|---|---|
| `foreground` | `#e3e8ef` | `#101827` | Primary text, values |
| `foreground-muted` | `#a3adbd` | `#435066` | Secondary text, descriptions |
| `foreground-subtle` | `#7d889b` | `#5c687c` | Labels, captions, column headers, metadata |
| `foreground-disabled` | `#535e71` | `#98a2b3` | Disabled text only (exempt from contrast rules) |

All of `foreground`, `foreground-muted`, `foreground-subtle` and `accent`
reach **4.5:1 on every surface** in both themes (tested).

### Accent and focus

| Token | Dark | Light | Use |
|---|---|---|---|
| `accent` | `#6aa5f2` | `#1d5bbf` | Links, active indicators, selected-row edge |
| `accent-solid` / `-hover` / `-foreground` | `#2b64c4` / `#306bce` / `#f5f8fd` | `#1f5fc8` / `#1a52ad` / `#ffffff` | Primary buttons |
| `accent-subtle` / `-foreground` | `#122440` / `#9cc3f7` | `#e3edfb` / `#17489a` | Selected rows, accent badges, text selection |
| `focus-ring` | `#8fbcff` | `#1f5fc8` | The focus indicator (≥ 3:1 on every surface) |

Use the accent sparingly: one primary button per view, the active item,
links. It is not a decoration color.

### Globe

`globe-space`, `globe-sea`, `globe-border`, `globe-atmosphere`, `globe-star`,
`globe-label`, `globe-label-halo`, `globe-aurora`, `globe-aurora-strong` and `globe-track` are read only by the 3D globe
([globe.md](globe.md)); do not use them for UI. `globe-selection` also marks
the selected event's card on the globe (`stroke-globe-selection`,
`bg-globe-selection`). They have the same values in both themes.

### Application status

For the state of the application and its data sources (a provider is
healthy, a request failed), **not** for event severity.

| Tone | Dark text / fill | Light text / fill | Meaning |
|---|---|---|---|
| `success` | `#4cc38a` / `#0f2a1f` | `#17784a` / `#e2f3ea` | Healthy, completed |
| `warning` | `#e5b84a` / `#2d2410` | `#8a5a00` / `#fbf0d6` | Degraded, stale, needs attention |
| `danger` | `#f26b6b` / `#321317` | `#b3262d` / `#fbe4e5` | Failed, destructive |
| `info` | `#62b3e0` / `#0f2533` | `#13668f` / `#e0f0f8` | Neutral information |

`danger-solid` (`#c4343a`) backs destructive buttons. Each tone's text color
reaches 4.5:1 on its own subtle fill and on every surface (tested). Always
pair a status color with an icon or a word.

## 4. Severity system

Events carry a severity level from the canonical event format, after OASIS
CAP 1.2 ([canonical-events.md §4](../architecture/canonical-events.md#4-severity)).
The UI vocabulary is in `src/lib/severity.ts` (`SEVERITY_LEVELS`,
`SEVERITY_LABELS`, `SEVERITY_RANK`, `isSeverityLevel`). When the generated API
client lands, its severity type must stay assignable to `SeverityLevel`.

| Level | Rank | Dark | Light | Meter |
|---|---|---|---|---|
| `unknown` | 0 | `#7d889b` slate | `#5c687c` | four dashed outlines |
| `minor` | 1 | `#62b3e0` steel blue | `#13668f` | ▂ |
| `moderate` | 2 | `#e5b84a` amber | `#8a5a00` | ▂▄ |
| `severe` | 3 | `#f08a47` orange | `#a8470c` | ▂▄▆ |
| `extreme` | 4 | `#f25a62` red | `#b3262d` | ▂▄▆█ |

Rules:

- The ramp runs cool to hot so the order reads without a legend. `unknown` is
  gray because "no severity given" is not "low severity".
- **Never by color alone.** `SeverityBadge` shows the meter and the level
  name; `compact` hides the name visually but keeps "Severity: Severe" for
  screen readers. `SeverityMeter` alone is decorative: pair it with a label.
- Sort by `SEVERITY_RANK`, not alphabetically.
- Each level has a `-subtle` fill for badges; the level color reaches 4.5:1
  on it and on every surface.
- Severity and status share some hues (minor/info, moderate/warning,
  extreme/danger). They never appear without their labels, so they are not
  confused; do not use a status badge to show severity or the reverse.

```tsx
<SeverityBadge level={event.severity.level} />
<SeverityBadge level={event.severity.level} compact />  // dense table cell
```

## 5. Data visualization colors

Charts use eight categorical slots, `chart-1` … `chart-8` (blue, orange, aqua,
yellow, magenta, green, violet, red), plus `chart-grid` and `chart-axis` for
chrome.

- **Assign slots in fixed order and never cycle.** A ninth series folds into
  "Other" or becomes small multiples.
- **Color follows the entity, not its rank**: filtering must not repaint the
  remaining series.
- The dark steps were validated against the panel surface (`#0d121c`): every
  adjacent pair stays distinguishable under color-vision deficiency (worst
  ΔE 10.1, target ≥ 8) and every slot clears 3:1 against the surface.
- For scatter plots, maps and other forms where every pair can touch, use at
  most the first three slots.
- In the light theme, slots 2–5 sit below 3:1 on white, so light-theme charts
  using them must carry direct labels or offer the table view.
- Text in charts (values, labels, legends) uses text tokens, never the series
  color. Gridlines are hairlines in `chart-grid`; one y-axis per chart.
- Severity on the globe or a chart uses the severity tokens, not chart slots.
- Every chart has a table view of the same data (`DataTable`).

**Event categories** have fixed slots in `features/events/category-style.ts`
(geopolitics 1, natural disasters 2, weather 3, cybersecurity 4, finance 5,
energy 6, maritime 7, everything else 8 "Other"). The globe uses all eight,
an exception to the three-slot rule for maps, because category is the
primary filter there; color is never the only cue: the legend, tooltip,
detail drawer and list view all name the category, and the category filter
can isolate one.

## 6. Typography

| Family | Token | Use |
|---|---|---|
| Inter Variable | `font-sans` (default) | All UI text |
| JetBrains Mono Variable | `font-mono` | Identifiers, coordinates, request IDs, numeric columns |

Both are self-hosted via Fontsource (no font CDN). Inter's `cv11` and `ss01`
features are on (single-storey a, open digits) for legibility at small sizes.

**Scale** (Tailwind `text-*`, denser than Tailwind's defaults):

| Utility | Size / line height |
|---|---|
| `text-2xs` | 11 / 16 px |
| `text-xs` | 12 / 16 px |
| `text-sm` | 13 / 20 px |
| `text-base` | 14 / 22 px (body) |
| `text-lg` | 16 / 24 px |
| `text-xl` | 18 / 26 px |
| `text-2xl` | 22 / 30 px |
| `text-3xl` | 28 / 36 px |

**Type roles.** Prefer these utilities to ad-hoc size and weight pairs:

| Role | Spec | Use |
|---|---|---|
| `type-display` | 22 px, 600, tight tracking | Page title (rare) |
| `type-heading` | 16 px, 600 | Dialog and drawer titles, section headings |
| `type-title` | 14 px, 600 | Card titles, empty-state titles |
| `type-body` | 14 px, 400 | Running text |
| `type-small` | 13 px, 400 | Descriptions, metadata |
| `type-label` | 11 px, 600, uppercase, 0.06em tracking | Column headers, section labels, the wordmark |
| `type-data` | 12 px mono, tabular and slashed-zero figures | Numbers in columns, IDs, coordinates |

Numbers that line up in columns use `type-data` (or `tabular-nums`). Large
standalone figures keep proportional figures.

## 7. Space, density, shape, elevation, motion

- **Spacing** uses Tailwind's 4 px scale. Inside components: 8–12 px
  padding (`px-3 py-2`). Between cards: 16 px (`gap-4`).
- **Control heights:** `xs` 24 px, `sm` 28 px, `md` 32 px (default), `lg`
  36 px. Table rows: 32 px compact (default), 40 px comfortable.
- **Radius:** `rounded-xs` 2 px (keys, tiny marks), `rounded-sm` 3 px
  (badges, tooltips, skeletons), `rounded-md` 4 px (buttons, cards, tables),
  `rounded-lg` 6 px (dialogs, bottom drawer). Nothing rounder; no pills.
- **Elevation:** only floating layers cast shadows: `shadow-popover`
  (tooltips), `shadow-overlay` (dialogs, drawers). Cards are flat.
- **Motion:** `animate-fade-in/out` (140/100 ms) for overlays and tooltips,
  `animate-slide-in/out-{right,left,bottom}` (180/140 ms) for drawers,
  `animate-pulse-subtle` for skeletons, `animate-spin` for spinners. All use
  `--ease-standard`. Under `prefers-reduced-motion: reduce`, or when the user
  picks "Reduce motion" in WorldNexus preferences (`html[data-motion=reduce]`,
  `useReducedMotion()` in code), every animation
  and transition is cut to 1 ms.

## 8. Components

All primitives accept `className` (merged with `cn()`, so later classes win)
and the props of the element they render.

### Button — `components/ui/button.tsx`

| Prop | Values | Notes |
|---|---|---|
| `variant` | `primary`, `secondary` (default), `outline`, `ghost`, `danger`, `link` | One `primary` per view |
| `size` | `xs`, `sm`, `md` (default), `lg`, `icon-xs`, `icon-sm`, `icon` | Icon sizes need `aria-label` |
| `loading` | boolean | Spinner, `aria-busy`, disabled; label stays |
| `asChild` | boolean | Style a child `<a>` as a button |

Defaults to `type="button"`. Icons are `lucide-react`, sized by the button.

### Badge — `components/ui/badge.tsx`

Non-interactive label. `tone`: `neutral` (default), `accent`, `success`,
`warning`, `danger`, `info`, `outline`; `size`: `sm`, `md`. The text carries
the meaning. For severity use `SeverityBadge`.

### Card — `components/ui/card.tsx`

`Card` (a `<section>`), `CardHeader`, `CardHeading`, `CardTitle` (`<h2>`;
change with care to keep the heading order), `CardDescription`,
`CardActions`, `CardContent`, `CardFooter`. Flat `surface-2`, subtle border,
40 px header. Put a `DataTable` in `CardContent className="p-0"` with
`className="rounded-none border-0"` on the table.

### Tooltip — `components/ui/tooltip.tsx`

`TooltipProvider` wraps the app once (done in `App.tsx`). Use
`<Tooltip content="…">` around one focusable element, or `TooltipRoot` /
`TooltipTrigger` / `TooltipContent` for full control. Opens after 400 ms on
hover and immediately on keyboard focus, closes on Escape, and becomes the
trigger's accessible description. **Tooltips supplement; never put the only
copy of essential information in one**, and never put interactive content in
one (touch users cannot reach it).

### DataTable — `components/ui/data-table.tsx`

```tsx
<DataTable
  caption="Recent events"            // accessible name; captionVisible to show it
  columns={columns}                  // DataTableColumn<Row>[]
  rows={data ?? []}
  getRowId={(row) => row.id}
  loading={query.isPending}
  error={query.isError ? <ErrorState … /> : undefined}
  emptyState={<EmptyState kind="no-results" title="No events match" />}
  onRowActivate={(row) => openDetail(row.id)}
  activeRowId={selectedId}
/>
```

Column options: `header` (required, also the accessible name),
`headerHidden`, `cell`, `sortValue` (makes it sortable; return `null` for
missing values, which sort last in both directions), `numeric` (right-aligned
`type-data`), `align`, `width`, `hideBelow: "sm" | "md" | "lg"`.

Behavior:

- Sticky header; the container scrolls in both directions (set a max height
  with `className`).
- Sorting cycles ascending → descending → original order and sets
  `aria-sort`. Uncontrolled by default (`defaultSort`); controlled with
  `sort` + `onSortChange`; `manualSort` when the server sorts.
- `loading` replaces rows with skeleton rows, sets `aria-busy` and announces
  "Loading {caption}".
- `error` or zero rows replace the body with that state; there is never a
  placeholder row.
- With `onRowActivate`, rows join the keyboard model below and the
  `activeRowId` row is marked `aria-current` with an accent edge.

### Dialog (modal) — `components/ui/dialog.tsx`

`Dialog`, `DialogTrigger`, `DialogContent` (`size`: `sm`, `md` default, `lg`;
`showClose`), `DialogHeader`, `DialogTitle` (required; `sr-only` to hide),
`DialogDescription` (or pass `aria-describedby={undefined}`), `DialogBody`
(scrolls), `DialogFooter`, `DialogClose`. Focus is trapped and returns to the
trigger; Escape and the close button close it; the page behind is inert.
Use a dialog for a decision or a short form, not for reading detail.

### Drawer — `components/ui/drawer.tsx`

Same parts with `Drawer` prefixes. `side`: `right` (default), `left`,
`bottom`; `size`: `sm`, `md` (default), `lg`. Side drawers are full width
below 640 px. Use a drawer for detail views and filters that keep the page in
view. Same focus and Escape behavior as the dialog.

### Popover — `components/ui/popover.tsx`

`Popover`, `PopoverTrigger`, `PopoverContent`, `PopoverClose`. A non-modal
panel anchored to its trigger, for pickers and short lists (the country
selector, notifications). Escape and an outside click close it; focus
returns to the trigger. Give `PopoverContent` an `aria-label`.

### Dropdown menu — `components/ui/dropdown-menu.tsx`

`DropdownMenu`, `DropdownMenuTrigger`, `DropdownMenuContent`,
`DropdownMenuItem`, `DropdownMenuRadioGroup` + `DropdownMenuRadioItem`,
`DropdownMenuLabel`, `DropdownMenuSeparator`. For commands and exclusive
choices (preferences). Arrow keys move, typing jumps to an item, Escape
closes.

### Loading, skeleton, empty and error states — `components/ui/states.tsx`, `skeleton.tsx`, `spinner.tsx`

| Component | Role | Use |
|---|---|---|
| `LoadingState label="Loading sources"` | `status`, polite | A region whose shape is unknown |
| `Skeleton`, `SkeletonText` | hidden from assistive tech | A region whose shape is known (cards, lists); the surrounding region announces loading |
| `Spinner` | hidden | Inside buttons and `LoadingState` |
| `EmptyState kind="empty" \| "no-results" \| "unavailable"` | — | Request succeeded with nothing to show / filters exclude everything / source not connected, disabled or not built |
| `ErrorState description reference action` | `alert` | The request failed. `reference` takes the API's request ID; never show stack traces, tokens or raw responses |

All take `density="compact"` for use inside tables and small panels.
Skeletons never contain sample text or numbers.

### Kbd — `components/ui/kbd.tsx`

A key for shortcut hints: `<Kbd>Esc</Kbd>`.

### SeverityBadge, SeverityMeter — `components/severity.tsx`

See [§4](#4-severity-system).

## 9. Data states and the no-fake-data rule

Every data region renders exactly one of: **data**, **loading**, **empty**
(with the right `kind`) or **error**. In practice, with a TanStack Query hook:

```tsx
if (query.isPending) return <LoadingState label="Loading events" />;
if (query.isError) return <ErrorState description="Events could not be loaded." reference={requestId} action={<Button onClick={() => query.refetch()}>Retry</Button>} />;
if (query.data.length === 0) return <EmptyState title="No events in this time range" />;
return <EventList events={query.data} />;
```

Never fill a component with sample rows, numbers, sparklines or map points to
make it look live, not in the app and not in a component gallery. A feature
whose source is not built yet shows `EmptyState kind="unavailable"` and says
so. Test fixtures are neutral ("Row A") or labelled recorded data
([ADR-0010](../decisions/0010-data-provenance.md)).

## 10. Keyboard navigation

| Where | Keys |
|---|---|
| Whole app | `Tab` / `Shift+Tab` move between controls in reading order. The first tab stop is a "Skip to main content" link |
| Buttons, links | `Enter` (and `Space` for buttons) activate |
| Sortable column header | `Enter` / `Space` cycle the sort |
| Table with `onRowActivate` | The body is **one** tab stop (the active row, else the last focused, else the first). `↑` / `↓` move one row, `Home` / `End` jump to the first and last row, `Enter` / `Space` activate. Controls inside a cell keep their own keys |
| Tooltip trigger | Focus opens, `Escape` closes |
| Dialog, drawer | Focus moves inside and is trapped; `Tab` cycles; `Escape` closes; focus returns to the trigger |

Rules for new components: native elements first (`<button>`, `<a href>`),
never `onClick` on a `<div>`; no positive `tabIndex`; composite widgets use a
single tab stop with arrow keys inside (roving tabindex); and every keyboard
behavior gets a test with `@testing-library/user-event`.

## 11. Focus indicators

- One indicator everywhere: a **2 px solid `focus-ring` outline with a 2 px
  offset**, shown on `:focus-visible` (keyboard), not on mouse clicks. It is
  set globally in `globals.css` and available as the `focus-ring` utility
  (`focus-visible:focus-ring`).
- `focus-ring` reaches 3:1 against every surface in both themes (tested), so
  it satisfies WCAG 2.2 *Focus Appearance* on any background.
- Table rows draw the outline inset (`-outline-offset-2`) so it is not clipped
  by the scroll container.
- Never remove an outline without replacing it. In forced-colors mode the
  ring uses the system `Highlight` color.

## 12. Responsive layout

Tailwind's breakpoints: `sm` 640 px, `md` 768 px, `lg` 1024 px, `xl` 1280 px,
`2xl` 1536 px. Design mobile-first, then add density at wider sizes.

- **Panels:** stack in one column below `md`; grid at `md` and up
  (`grid gap-4 md:grid-cols-2`, `xl:grid-cols-3`).
- **Tables:** scroll horizontally in their container; drop low-priority
  columns with `hideBelow`. Never shrink text below `text-xs` to fit.
- **Dialogs:** at most viewport width minus 32 px and height minus 32 px; the
  body scrolls. Footer buttons stack (primary on top) below `sm`.
- **Drawers:** full width below `sm`; `bottom` for mobile filter sheets.
- **Touch:** controls are at least 24 × 24 px (WCAG 2.2 target size); use
  `md` (32 px) or larger for primary touch actions.
- Use `dvh` units for full-height layouts so mobile browser chrome does not
  cut content.

## 13. Accessibility checklist for new UI

- [ ] Text and focus pairs come from tokens (contrast is tested there).
- [ ] Meaning is never color alone (label, icon or shape too).
- [ ] Every control has an accessible name; icon-only buttons have `aria-label`.
- [ ] Every table has a `caption`; every dialog and drawer a title.
- [ ] Loading regions use `role="status"`; errors use `role="alert"`.
- [ ] Fully usable with the keyboard; focus visible; focus returns after overlays.
- [ ] Works at 320 px width and at 200 % zoom.
- [ ] Respects `prefers-reduced-motion`.
- [ ] Globe data also has a non-WebGL view (a `DataTable`).
- [ ] Source content is rendered as text, never with `dangerouslySetInnerHTML`.

## 14. Adding or changing components

- Add shadcn components with the CLI from `apps/web`
  (`pnpm dlx shadcn@latest add <name>`; `components.json` is configured), then
  **restyle them to the tokens**: replace shadcn's color names (`primary`,
  `muted`, `ring`, ...) with ours, use our radii and heights, and add tests.
  The CLI-generated code is ours to change (ADR-0007).
- Primitives in `components/ui/` stay domain-free. Anything that knows about
  events, sources or severity goes in `components/` (shared by two or more
  features) or in a feature folder.
- Do not export non-component values from a `.tsx` component file (React
  Refresh); put helpers in `src/lib/`.
- New tokens: add to both theme blocks in `tokens.css`, map in
  `globals.css`, extend `tests/design-tokens.test.ts`, document here.

## 15. Testing

- `tests/design-tokens.test.ts`: WCAG contrast for every text, status,
  severity, focus and chart token pairing, in both themes, and that both
  themes define the same tokens.
- Component tests colocated as `*.test.tsx`: keyboard behavior (tabbing,
  arrows, Escape, focus return and trapping), ARIA roles and states
  (`aria-sort`, `aria-busy`, `aria-current`, `status`, `alert`), and the
  loading, empty and error paths.
- Run with `make test` (all) or
  `docker compose run --rm --no-deps web pnpm test` (frontend only).
