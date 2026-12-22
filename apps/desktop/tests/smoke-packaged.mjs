// Smoke test for a packaged build: `node tests/smoke-packaged.mjs <binary>`
// (on Linux under xvfb-run). Packaged builds disable --inspect with Electron
// fuses, so Playwright's Electron driver cannot attach; this starts the binary
// with a Chromium debugging port instead and checks that the bundled web app,
// the preload bridge and the renderer sandbox are in place.
import { spawn } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "@playwright/test";

const binary = process.argv[2];
if (!binary) {
  console.error("usage: node tests/smoke-packaged.mjs <path to packaged binary>");
  process.exit(2);
}
const profile = mkdtempSync(join(tmpdir(), "worldnexus-smoke-"));
const port = 9333;
const child = spawn(
  binary,
  [`--user-data-dir=${profile}`, `--remote-debugging-port=${String(port)}`, "--no-sandbox"],
  { stdio: "ignore" },
);
try {
  let browser;
  for (let attempt = 0; attempt < 30 && !browser; attempt += 1) {
    await new Promise((resolve) => setTimeout(resolve, 500));
    browser = await chromium
      .connectOverCDP(`http://127.0.0.1:${String(port)}`)
      .catch(() => undefined);
  }
  if (!browser) throw new Error("The packaged app did not start.");
  const page = browser.contexts()[0]?.pages()[0];
  if (!page) throw new Error("The packaged app opened no window.");
  await page.getByRole("heading", { name: "Desktop settings" }).waitFor({ timeout: 15_000 });
  const checks = await page.evaluate(() => ({
    url: globalThis.location.href,
    bridge: typeof globalThis.worldnexusDesktop,
    require: typeof globalThis.require,
  }));
  if (
    !checks.url.startsWith("worldnexus://app/") ||
    checks.bridge !== "object" ||
    checks.require !== "undefined"
  ) {
    throw new Error(`Unexpected state: ${JSON.stringify(checks)}`);
  }
  console.log(`packaged app OK: ${JSON.stringify(checks)}`);
  await browser.close();
} finally {
  child.kill();
  rmSync(profile, { recursive: true, force: true });
}
