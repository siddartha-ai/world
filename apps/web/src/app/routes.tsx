import { Suspense, type ReactNode } from "react";
import type { RouteObject } from "react-router";
import { LoadingState } from "@/components/ui/states";
import { ComingSoonPage, NotFoundPage, RouteError } from "@/features/shell";
import { SECTIONS, sectionById } from "./navigation";
import { Root } from "./root";
import {
  AnalystPage,
  CountriesPage,
  CountryComparePage,
  CountryProfilePage,
  DesktopSettingsPage,
  DevelopersPage,
  DomainPage,
  EventPage,
  ExplorerPage,
  ImpactGraphPage,
  MobileAlertsPage,
  MobileCountriesPage,
  MobileCountryPage,
  MobileEventPage,
  MobileFeedPage,
  MobileMapPage,
  MobileSavedPage,
  MobileSearchPage,
  MobileShell,
  OverviewPage,
  ReplayPage,
  SavedScenarioPage,
  ScenarioBuilderPage,
  ScenarioLabPage,
} from "./pages";

/*
 * Route table. Every page except the shell is lazy-loaded, so a section's code
 * (and heavy dependencies such as the globe) download only when it is opened.
 *
 * Sections whose status is "coming-soon" render ComingSoonPage. To ship a
 * section, add its lazy page to pages.ts and PAGES and set its status to "available".
 *
 * The mobile companion lives under /m with its own layout (docs/frontend/mobile.md).
 */

const PAGES: Partial<Record<string, ReactNode>> = {
  overview: <OverviewPage />,
  live: <ExplorerPage />,
  developers: <DevelopersPage />,
  "ai-intelligence": <AnalystPage />,
  countries: <CountriesPage />,
  "impact-graph": <ImpactGraphPage />,
  "scenario-lab": <ScenarioLabPage />,
  replay: <ReplayPage />,
  geopolitics: <DomainPage key="geopolitics" section={sectionById("geopolitics")} />,
  finance: <DomainPage key="finance" section={sectionById("finance")} />,
  cyber: <DomainPage key="cyber" section={sectionById("cyber")} />,
  climate: <DomainPage key="climate" section={sectionById("climate")} />,
  maritime: <DomainPage key="maritime" section={sectionById("maritime")} />,
  infrastructure: <DomainPage key="infrastructure" section={sectionById("infrastructure")} />,
  technology: <DomainPage key="technology" section={sectionById("technology")} />,
};

function sectionRoute(id: string): RouteObject {
  const section = sectionById(id);
  const page = section.status === "available" ? PAGES[id] : undefined;
  const element = page ?? <ComingSoonPage section={section} />;
  return section.path === "/" ? { index: true, element } : { path: section.path.slice(1), element };
}

export const routes: RouteObject[] = [
  {
    path: "/m",
    element: (
      <Suspense fallback={<LoadingState label="Loading…" className="h-dvh" />}>
        <MobileShell />
      </Suspense>
    ),
    errorElement: <RouteError />,
    children: [
      {
        errorElement: <RouteError />,
        children: [
          { index: true, element: <MobileFeedPage /> },
          { path: "events/:eventId", element: <MobileEventPage /> },
          { path: "map", element: <MobileMapPage /> },
          { path: "countries", element: <MobileCountriesPage /> },
          { path: "countries/:code", element: <MobileCountryPage /> },
          { path: "saved", element: <MobileSavedPage /> },
          { path: "alerts", element: <MobileAlertsPage /> },
          { path: "search", element: <MobileSearchPage /> },
          { path: "*", element: <NotFoundPage /> },
        ],
      },
    ],
  },
  {
    path: "/",
    element: <Root />,
    errorElement: <RouteError />,
    children: [
      {
        errorElement: <RouteError />,
        children: [
          ...SECTIONS.map((s) => sectionRoute(s.id)),
          // Country Intelligence sub-pages ("compare" before the :code match).
          { path: "countries/compare", element: <CountryComparePage /> },
          { path: "countries/:code", element: <CountryProfilePage /> },
          { path: "events/:eventId", element: <EventPage /> },
          // Desktop app settings (ADR-0042); explains itself in a browser.
          { path: "desktop", element: <DesktopSettingsPage /> },
          // Scenario Lab sub-pages ("new/:model" before the :id match).
          { path: "scenario-lab/new/:model", element: <ScenarioBuilderPage /> },
          { path: "scenario-lab/:id", element: <SavedScenarioPage /> },
          { path: "*", element: <NotFoundPage /> },
        ],
      },
    ],
  },
];
