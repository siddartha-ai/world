import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import { dirname } from "node:path";
import type { DesktopSettings, SaveResult } from "../shared/contract.js";

/*
 * Local settings: a small JSON file in the app's user-data folder. Nothing in
 * it is secret (the API key is kept by the credential store), and every value
 * is validated when read and when saved.
 */

export const DEFAULT_SETTINGS: DesktopSettings = {
  serverUrl: null,
  notifications: true,
  checkForUpdates: true,
};

const MAX_URL_LENGTH = 2048;
const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "[::1]"]);

/**
 * A server URL the app may send requests (and the API key) to: https, or http
 * only to this machine; no credentials, query or fragment. Returns the
 * normalized URL without a trailing slash, or an error message.
 */
export function normalizeServerUrl(raw: string): { url: string } | { error: string } {
  const text = raw.trim();
  if (!text) return { error: "Enter the server address." };
  if (text.length > MAX_URL_LENGTH) return { error: "The address is too long." };
  let url: URL;
  try {
    url = new URL(text);
  } catch {
    return { error: "Enter a full address, such as https://worldnexus.example.org." };
  }
  if (url.protocol !== "https:" && url.protocol !== "http:") {
    return { error: "The address must start with https://." };
  }
  if (url.protocol === "http:" && !LOCAL_HOSTS.has(url.hostname)) {
    return {
      error: "Use https:// for servers on other machines; http:// is allowed only for localhost.",
    };
  }
  if (url.username || url.password)
    return { error: "Do not put a user name or password in the address." };
  if (url.search || url.hash) return { error: "Leave out ? and # parts." };
  const path = url.pathname.replace(/\/+$/, "");
  return { url: `${url.origin}${path}` };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Settings from untrusted JSON; unknown or invalid values fall back to the defaults. */
export function parseSettings(raw: unknown): DesktopSettings {
  if (!isRecord(raw)) return { ...DEFAULT_SETTINGS };
  const server = typeof raw.serverUrl === "string" ? normalizeServerUrl(raw.serverUrl) : null;
  return {
    serverUrl: server && "url" in server ? server.url : null,
    notifications:
      typeof raw.notifications === "boolean" ? raw.notifications : DEFAULT_SETTINGS.notifications,
    checkForUpdates:
      typeof raw.checkForUpdates === "boolean"
        ? raw.checkForUpdates
        : DEFAULT_SETTINGS.checkForUpdates,
  };
}

/** Applies a patch from the web app, rejecting it whole if any value is invalid. */
export function applyPatch(current: DesktopSettings, patch: unknown): SaveResult {
  if (!isRecord(patch)) return { ok: false, error: "Invalid settings." };
  const next: DesktopSettings = { ...current };
  for (const [key, value] of Object.entries(patch)) {
    switch (key) {
      case "serverUrl": {
        if (value === null) {
          next.serverUrl = null;
          break;
        }
        if (typeof value !== "string") return { ok: false, error: "Invalid server address." };
        const result = normalizeServerUrl(value);
        if ("error" in result) return { ok: false, error: result.error };
        next.serverUrl = result.url;
        break;
      }
      case "notifications":
      case "checkForUpdates":
        if (typeof value !== "boolean") return { ok: false, error: `Invalid value for ${key}.` };
        next[key] = value;
        break;
      default:
        return { ok: false, error: `Unknown setting ${key}.` };
    }
  }
  return { ok: true, settings: next };
}

/** Reads and writes the settings file; writes go through a temporary file. */
export class SettingsFile {
  private cached: DesktopSettings | null = null;

  constructor(private readonly path: string) {}

  async read(): Promise<DesktopSettings> {
    if (this.cached) return this.cached;
    try {
      this.cached = parseSettings(JSON.parse(await readFile(this.path, "utf8")) as unknown);
    } catch {
      this.cached = { ...DEFAULT_SETTINGS };
    }
    return this.cached;
  }

  /** Saves a patch from the renderer (validated by applyPatch). */
  async save(patch: unknown): Promise<SaveResult> {
    const result = applyPatch(await this.read(), patch);
    if (!result.ok) return result;
    await mkdir(dirname(this.path), { recursive: true });
    const temporary = `${this.path}.tmp`;
    await writeFile(temporary, `${JSON.stringify(result.settings, null, 2)}\n`, { mode: 0o600 });
    await rename(temporary, this.path);
    this.cached = result.settings;
    return result;
  }
}
