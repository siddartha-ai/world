import { defineConfig } from "@playwright/test";

/*
 * Desktop journey: launches the built app with Electron against a running API
 * (DESKTOP_E2E_SERVER, default http://127.0.0.1:8001, e.g. the seeded e2e
 * API from docs/testing.md). Needs a display; on Linux run under xvfb-run.
 */
export default defineConfig({
  testDir: "tests/e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  retries: 0,
  workers: 1,
  reporter: "list",
  use: { trace: "off" },
});
