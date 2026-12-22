/*
 * The bridge between the desktop shell and the web app (ADR-0042). The web
 * app checks `version` and the function names before using it
 * (apps/web/src/lib/desktop.ts); a breaking change bumps the version.
 */

export const BRIDGE_VERSION = 1;
export const BRIDGE_GLOBAL = "worldnexusDesktop";

export const APP_SCHEME = "worldnexus";
export const APP_HOST = "app";
export const APP_ORIGIN = `${APP_SCHEME}://${APP_HOST}`;

export const CHANNELS = {
  info: "worldnexus:info",
  getSettings: "worldnexus:settings:get",
  saveSettings: "worldnexus:settings:save",
  credentialStatus: "worldnexus:credentials:status",
  setApiKey: "worldnexus:credentials:set",
  clearApiKey: "worldnexus:credentials:clear",
  checkForUpdates: "worldnexus:updates:check",
  notify: "worldnexus:notify",
  navigate: "worldnexus:navigate",
} as const;

export interface DesktopSettings {
  /** The WorldNexus server the app talks to, e.g. https://worldnexus.example.org. */
  serverUrl: string | null;
  /** Native notifications for watchlist alerts. */
  notifications: boolean;
  /** Look for a newer release once a day. */
  checkForUpdates: boolean;
}

export type SettingsPatch = Partial<DesktopSettings>;

export type SaveResult = { ok: true; settings: DesktopSettings } | { ok: false; error: string };

export interface AppInfo {
  version: string;
  platform: string;
  releasesPage: string;
}

/**
 * Where the API key lives: the OS credential store (Keychain, DPAPI,
 * libsecret/KWallet through Electron safeStorage), or memory only for this
 * session when no OS store is available.
 */
export interface CredentialStatus {
  stored: boolean;
  storage: "keychain" | "session";
  backend: string;
}

export type CredentialResult =
  { ok: true; status: CredentialStatus } | { ok: false; error: string };

export type UpdateResult =
  | { status: "current"; current: string; latest: string }
  | { status: "available"; current: string; latest: string; url: string }
  | { status: "none_published"; current: string }
  | { status: "error"; current: string; error: string };

export interface NotificationRequest {
  title: string;
  body: string;
  /** App path to open when the notification is clicked, e.g. "/?cat=conflict". */
  path: string;
}
