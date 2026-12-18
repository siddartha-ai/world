# ADR-0022: Frontend design system and its dependencies

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

The project owner asked for the frontend design system before any data view
exists: a dark-first "intelligence command center" look (deep navy and
charcoal surfaces, subtle borders, restrained accents, dense but readable
data, minimal animation), built with React, TypeScript, Tailwind CSS and
shadcn/ui (ADR-0007), with tokens, theme variables, typography, color and
severity systems, buttons, badges, cards, tooltips, data tables, modals,
drawers, loading, skeleton, empty and error states, keyboard navigation,
responsive layouts and visible focus indicators. Components must not use fake
data to look operational (ADR-0010). The owner asked not to be consulted on
details, so the choices below were made and recorded here. Tailwind and
shadcn/ui initialization were already Phase 1 roadmap items.

## Decision

1. **Tokens are CSS custom properties, mapped into Tailwind 4.**
   `src/styles/tokens.css` declares every theme-dependent value (colors,
   elevation) once per theme; `src/styles/globals.css` maps them into
   Tailwind's `@theme` as semantic utilities (`bg-surface-2`,
   `text-foreground-muted`, `text-severity-severe`, ...) and defines the
   type scale, radii, motion and type-role utilities (`type-label`,
   `type-data`, ...). Tailwind's default color palette is removed, so only
   system colors exist.
2. **Dark is the default theme**; a light theme exists under
   `<html data-theme="light">` with the same token names, for daylight use
   and printing. No theme switcher UI yet: that belongs to the app shell.
3. **Contrast is tested, not eyeballed.** `tests/design-tokens.test.ts`
   parses `tokens.css` and asserts WCAG 2.2 ratios in both themes (4.5:1 for
   text, 3:1 for focus rings and graphical marks).
4. **Severity has its own scale**, separate from application status colors,
   following the canonical event levels (OASIS CAP 1.2: unknown, minor,
   moderate, severe, extreme). It is never shown by color alone: a four-step
   meter and the level name always accompany the hue.
5. **The categorical chart palette** is a fixed, ordered eight-slot palette
   with per-theme steps, validated for color-vision deficiency separation
   against the dark panel surface.
6. **shadcn/ui conventions, owned code.** `components.json` configures the
   shadcn CLI (`@/` alias, `src/styles/globals.css`); primitives in
   `src/components/ui/` follow shadcn's structure but use our tokens and a
   denser, flatter style. `src/components/severity.tsx` is the first shared
   composite (it knows the event severity vocabulary, so it is not in `ui/`).
7. **The data table is ours, not TanStack Table.** Sorting, keyboard row
   navigation, responsive column hiding and loading/empty/error states are a
   few hundred lines; a table library can be adopted by ADR when column
   resizing, virtualization or grouping are needed.
8. **New dependencies**, all MIT, ISC or Apache-2.0 (fonts: SIL OFL 1.1, credited in
   `NOTICE`):
   - runtime: `radix-ui` (accessible dialog and tooltip primitives under
     shadcn/ui), `class-variance-authority`, `clsx`, `tailwind-merge`
     (shadcn's variant and class utilities), `lucide-react` (shadcn's icon
     set, tree-shaken per icon), `@fontsource-variable/inter` and
     `@fontsource-variable/jetbrains-mono` (self-hosted fonts: no request to
     a font CDN, so no third-party tracking and it works offline);
   - build/dev: `tailwindcss`, `@tailwindcss/vite`,
     `@testing-library/user-event` (realistic keyboard tests).

## Consequences

- Features style themselves with semantic utilities and get both themes,
  contrast guarantees and consistent density without choosing colors.
- A raw Tailwind color (`bg-blue-500`) silently produces no style; reviewers
  should watch for it. Arbitrary values (`bg-[#123456]`) remain possible and
  are not allowed by convention (docs/frontend/design-system.md).
- Changing a token means re-running the token tests; a failing ratio blocks
  the change.
- The fonts add about 90 kB of woff2 files for basic Latin (Inter 48 kB,
  JetBrains Mono 40 kB); other scripts' files load only when a page uses
  those glyphs.
- Owning the table means maintaining it; its tests cover sorting, keyboard
  navigation and the state rows.

## Alternatives considered

- **Tailwind's default palette with conventions only:** easy to drift into
  generic SaaS colors; removing it enforces the system.
- **TanStack Table now:** powerful, but nothing needs its features yet and it
  would be one more dependency (CLAUDE.md: avoid unnecessary dependencies).
- **System font stack only:** no download, but rendering and figure widths
  differ across platforms, which hurts dense numeric tables.
- **Google Fonts CDN:** leaks visitor IPs to a third party and fails offline.
- **A separate "Sheet" plus a gesture-based mobile drawer library (vaul):**
  one dialog-based drawer with a bottom variant covers the need without a
  gesture dependency.
