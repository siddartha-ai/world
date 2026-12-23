import { lazy } from "react";

/*
 * Lazy page components: each section's code downloads only when it is opened.
 * Pages are named exports of their feature's index.ts.
 */

export const DevelopersPage = lazy(() =>
  import("@/features/developers").then((m) => ({ default: m.DevelopersPage })),
);

export const OverviewPage = lazy(() =>
  import("@/features/overview").then((m) => ({ default: m.OverviewPage })),
);

export const AnalystPage = lazy(() =>
  import("@/features/analyst").then((m) => ({ default: m.AnalystPage })),
);

export const CountriesPage = lazy(() =>
  import("@/features/countries").then((m) => ({ default: m.CountriesPage })),
);

export const CountryProfilePage = lazy(() =>
  import("@/features/countries").then((m) => ({ default: m.CountryProfilePage })),
);

export const CountryComparePage = lazy(() =>
  import("@/features/countries").then((m) => ({ default: m.CountryComparePage })),
);

export const ImpactGraphPage = lazy(() =>
  import("@/features/impact-graph").then((m) => ({ default: m.ImpactGraphPage })),
);

export const ExplorerPage = lazy(() =>
  import("@/features/explorer").then((m) => ({ default: m.ExplorerPage })),
);

export const EventPage = lazy(() =>
  import("@/features/explorer").then((m) => ({ default: m.EventPage })),
);

export const ScenarioLabPage = lazy(() =>
  import("@/features/scenario-lab").then((m) => ({ default: m.ScenarioLabPage })),
);

export const ScenarioBuilderPage = lazy(() =>
  import("@/features/scenario-lab").then((m) => ({ default: m.ScenarioBuilderPage })),
);

export const SavedScenarioPage = lazy(() =>
  import("@/features/scenario-lab").then((m) => ({ default: m.SavedScenarioPage })),
);

export const ReplayPage = lazy(() =>
  import("@/features/replay").then((m) => ({ default: m.ReplayPage })),
);

/** One page for the seven domain sections; `section` says which. */
export const DomainPage = lazy(() =>
  import("@/features/domains").then((m) => ({ default: m.DomainPage })),
);

/* The mobile companion (/m): its own layout and pages, one chunk per page. */
export const MobileShell = lazy(() =>
  import("@/features/mobile").then((m) => ({ default: m.MobileShell })),
);

export const MobileFeedPage = lazy(() =>
  import("@/features/mobile").then((m) => ({ default: m.MobileFeedPage })),
);

export const MobileEventPage = lazy(() =>
  import("@/features/mobile").then((m) => ({ default: m.MobileEventPage })),
);

export const MobileMapPage = lazy(() =>
  import("@/features/mobile").then((m) => ({ default: m.MobileMapPage })),
);

export const MobileCountriesPage = lazy(() =>
  import("@/features/mobile").then((m) => ({ default: m.MobileCountriesPage })),
);

export const MobileCountryPage = lazy(() =>
  import("@/features/mobile").then((m) => ({ default: m.MobileCountryPage })),
);

export const MobileSavedPage = lazy(() =>
  import("@/features/mobile").then((m) => ({ default: m.MobileSavedPage })),
);

export const MobileAlertsPage = lazy(() =>
  import("@/features/mobile").then((m) => ({ default: m.MobileAlertsPage })),
);

export const MobileSearchPage = lazy(() =>
  import("@/features/mobile").then((m) => ({ default: m.MobileSearchPage })),
);

export const DesktopSettingsPage = lazy(() =>
  import("@/features/desktop").then((m) => ({ default: m.DesktopSettingsPage })),
);
