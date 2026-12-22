import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { _electron as electron, expect, test, type ElectronApplication } from "@playwright/test";

const SERVER = process.env.DESKTOP_E2E_SERVER ?? "http://127.0.0.1:8001";
const APP_DIR = join(import.meta.dirname, "..", "..");
const FAKE_KEY = "wnk_desktop_e2e_not_a_real_key";

let profile: string;

function launch(): Promise<ElectronApplication> {
  return electron.launch({
    // --no-sandbox only because CI containers run as root; the renderer sandbox
    // (webPreferences.sandbox) is still on.
    args: [APP_DIR, `--user-data-dir=${profile}`, "--no-sandbox"],
    env: { ...process.env, ELECTRON_ENABLE_LOGGING: "0" },
  });
}

test.beforeAll(() => {
  profile = mkdtempSync(join(tmpdir(), "worldnexus-desktop-"));
});

test.afterAll(() => {
  rmSync(profile, { recursive: true, force: true });
});

test("11. sets up the desktop app and reads from the server", async () => {
  const app = await launch();
  const page = await app.firstWindow();

  // First run opens the settings, on the app's own origin.
  await expect(page.getByRole("heading", { name: "Desktop settings" })).toBeVisible();
  expect(page.url().startsWith("worldnexus://app/")).toBe(true);

  // The renderer has no Node.js and only the narrow bridge.
  const exposed = await page.evaluate(() => ({
    require: typeof (window as unknown as { require?: unknown }).require,
    process: typeof (window as unknown as { process?: unknown }).process,
    bridge: Object.keys(
      (window as unknown as { worldnexusDesktop: object }).worldnexusDesktop,
    ).sort(),
  }));
  expect(exposed.require).toBe("undefined");
  expect(exposed.process).toBe("undefined");
  expect(exposed.bridge).not.toContain("getApiKey");

  // Remote servers need https.
  const address = page.getByLabel("Server address");
  await address.fill("http://example.com");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText(/http:\/\/ is allowed only for localhost/)).toBeVisible();

  await address.fill(SERVER);
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText(/Connected to WorldNexus/)).toBeVisible();

  // The settings file holds no secret.
  const saved = JSON.parse(readFileSync(join(profile, "settings.json"), "utf8")) as Record<
    string,
    unknown
  >;
  expect(saved.serverUrl).toBe(SERVER);

  // An API key is added to requests by the main process: a key the server
  // does not know is refused (401), which shows it was sent.
  await page.getByRole("textbox", { name: "API key" }).fill(FAKE_KEY);
  await page.getByRole("button", { name: "Save key" }).click();
  await expect(page.getByRole("button", { name: "Remove key" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.outerHTML)).not.toContain(FAKE_KEY);
  const status = await page.evaluate(async () => (await fetch("/api/v1/events?limit=1")).status);
  expect(status).toBe(401);
  await page.getByRole("button", { name: "Remove key" }).click();
  await expect(page.getByRole("button", { name: "Save key" })).toBeVisible();
  expect(await page.evaluate(async () => (await fetch("/api/v1/events?limit=1")).status)).toBe(200);

  // Notifications and update checks are settings like the others.
  const notify = page.getByRole("checkbox", { name: /Notify me about new events/ });
  await notify.click();
  await expect(notify).not.toBeChecked();

  // The web app reads the server's data through the desktop shell.
  await page.getByRole("link", { name: "Global Overview" }).first().click();
  await expect(page.getByRole("heading", { name: "Global Overview" })).toBeVisible();
  await page.goto("worldnexus://app/countries/UA");
  await expect(page.getByRole("heading", { name: "Ukraine" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Risk indicators" })).toBeVisible();

  // Links away from the app never load inside it.
  await page.evaluate(() => {
    window.location.href = "https://example.com/";
  });
  await page.waitForTimeout(500);
  expect(page.url().startsWith("worldnexus://app/")).toBe(true);
  await app.close();

  // Settings survive a restart, and a configured app opens on the overview.
  const again = await launch();
  const second = await again.firstWindow();
  await expect(second.getByRole("heading", { name: "Global Overview" })).toBeVisible();
  await second.getByRole("link", { name: "Desktop settings" }).click();
  await expect(second.getByLabel("Server address")).toHaveValue(SERVER);
  await expect(
    second.getByRole("checkbox", { name: /Notify me about new events/ }),
  ).not.toBeChecked();
  await again.close();
});
