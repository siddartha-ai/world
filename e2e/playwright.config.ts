import { defineConfig, devices } from "@playwright/test";

/*
 * End-to-end journeys against a running WorldNexus stack (web + api + db + redis)
 * whose database was seeded from recorded real data (`python -m tests.e2e_seed`
 * in apps/api; `make e2e` does it all). See e2e/README.md.
 */
const baseURL = process.env.E2E_BASE_URL ?? "http://localhost:5173";
// Only for a machine whose preinstalled browser differs from this Playwright version.
const executablePath = process.env.E2E_CHROMIUM_EXECUTABLE_PATH || undefined;

export default defineConfig({
  testDir: "./tests",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  outputDir: "test-results",
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    viewport: { width: 1440, height: 900 },
    // Full Chromium in headless mode. Playwright's default, the smaller headless shell,
    // reports notifications as blocked even when the permission is granted.
    channel: "chromium",
    launchOptions: {
      executablePath,
      // Software WebGL, so the 3D globe renders in headless Chromium without a GPU.
      args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
    },
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
  ],
});
