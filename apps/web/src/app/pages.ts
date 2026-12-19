import { lazy } from "react";

/*
 * Lazy page components: each section's code downloads only when it is opened.
 * Pages are named exports of their feature's index.ts.
 */

export const DevelopersPage = lazy(() =>
  import("@/features/developers").then((m) => ({ default: m.DevelopersPage })),
);

export const AnalystPage = lazy(() =>
  import("@/features/analyst").then((m) => ({ default: m.AnalystPage })),
);
