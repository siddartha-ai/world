import { mkdtemp, readFile, rm, stat } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import {
  applyPatch,
  DEFAULT_SETTINGS,
  normalizeServerUrl,
  parseSettings,
  SettingsFile,
} from "../../src/main/settings.js";

describe("normalizeServerUrl", () => {
  it.each([
    ["https://worldnexus.example.org/", "https://worldnexus.example.org"],
    ["  https://example.org/wn//  ", "https://example.org/wn"],
    ["http://localhost:8000", "http://localhost:8000"],
    ["http://127.0.0.1:8001/", "http://127.0.0.1:8001"],
    ["http://[::1]:8000", "http://[::1]:8000"],
  ])("accepts %s", (raw, url) => {
    expect(normalizeServerUrl(raw)).toEqual({ url });
  });

  it.each([
    ["", "Enter the server address."],
    ["worldnexus.example.org", "Enter a full address"],
    ["ftp://example.org", "must start with https://"],
    ["http://example.org", "allowed only for localhost"],
    ["http://192.168.1.5:8000", "allowed only for localhost"],
    ["https://user:pw@example.org", "user name or password"],
    ["https://example.org/?x=1", "Leave out ? and #"],
    ["https://example.org/#top", "Leave out ? and #"],
    [`https://example.org/${"a".repeat(2100)}`, "too long"],
  ])("rejects %j", (raw, message) => {
    const result = normalizeServerUrl(raw);
    expect("error" in result && result.error).toContain(message);
  });
});

describe("parseSettings", () => {
  it("falls back to defaults for missing or invalid values", () => {
    expect(parseSettings(null)).toEqual(DEFAULT_SETTINGS);
    expect(parseSettings({ serverUrl: "http://evil.example", notifications: "yes" })).toEqual(
      DEFAULT_SETTINGS,
    );
    expect(
      parseSettings({ serverUrl: "https://a.example/", notifications: false, extra: 1 }),
    ).toEqual({ ...DEFAULT_SETTINGS, serverUrl: "https://a.example", notifications: false });
  });
});

describe("applyPatch", () => {
  it("applies valid values and rejects the whole patch otherwise", () => {
    expect(
      applyPatch(DEFAULT_SETTINGS, { serverUrl: "https://a.example", checkForUpdates: false }),
    ).toEqual({
      ok: true,
      settings: { serverUrl: "https://a.example", notifications: true, checkForUpdates: false },
    });
    expect(applyPatch(DEFAULT_SETTINGS, { serverUrl: null })).toEqual({
      ok: true,
      settings: DEFAULT_SETTINGS,
    });
    expect(
      applyPatch(DEFAULT_SETTINGS, { notifications: false, serverUrl: "http://x.example" }),
    ).toMatchObject({
      ok: false,
    });
    expect(applyPatch(DEFAULT_SETTINGS, { apiKey: "secret" })).toEqual({
      ok: false,
      error: "Unknown setting apiKey.",
    });
    expect(applyPatch(DEFAULT_SETTINGS, "nope")).toMatchObject({ ok: false });
  });
});

describe("SettingsFile", () => {
  let dir: string;
  afterEach(async () => {
    await rm(dir, { recursive: true, force: true });
  });

  it("persists saved settings with owner-only permissions", async () => {
    dir = await mkdtemp(join(tmpdir(), "wn-settings-"));
    const path = join(dir, "nested", "settings.json");
    const file = new SettingsFile(path);
    expect(await file.read()).toEqual(DEFAULT_SETTINGS);
    expect(await file.save({ serverUrl: "https://a.example" })).toMatchObject({ ok: true });
    expect(JSON.parse(await readFile(path, "utf8"))).toMatchObject({
      serverUrl: "https://a.example",
    });
    if (process.platform !== "win32") expect((await stat(path)).mode & 0o777).toBe(0o600);
    expect(await new SettingsFile(path).read()).toMatchObject({ serverUrl: "https://a.example" });
    expect(await file.save({ serverUrl: "nope" })).toMatchObject({ ok: false });
    expect(await new SettingsFile(path).read()).toMatchObject({ serverUrl: "https://a.example" });
  });
});
