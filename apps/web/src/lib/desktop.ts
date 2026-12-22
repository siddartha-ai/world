/*
 * The desktop app's bridge (apps/desktop, ADR-0042). In a browser it is absent
 * and everything here returns null. The shape is checked before use, because
 * the global could be anything; the contract is versioned on the desktop side
 * in apps/desktop/src/shared/contract.ts.
 */

export interface DesktopSettings {
  serverUrl: string | null;
  notifications: boolean;
  checkForUpdates: boolean;
}

export type DesktopSaveResult =
  { ok: true; settings: DesktopSettings } | { ok: false; error: string };

export interface DesktopCredentialStatus {
  stored: boolean;
  storage: "keychain" | "session";
  backend: string;
}

export type DesktopCredentialResult =
  { ok: true; status: DesktopCredentialStatus } | { ok: false; error: string };

export type DesktopUpdateResult =
  | { status: "current"; current: string; latest: string }
  | { status: "available"; current: string; latest: string; url: string }
  | { status: "none_published"; current: string }
  | { status: "error"; current: string; error: string };

export interface DesktopAppInfo {
  version: string;
  platform: string;
  releasesPage: string;
}

export interface DesktopBridge {
  version: 1;
  info: () => Promise<DesktopAppInfo>;
  getSettings: () => Promise<DesktopSettings>;
  saveSettings: (patch: Partial<DesktopSettings>) => Promise<DesktopSaveResult>;
  credentialStatus: () => Promise<DesktopCredentialStatus>;
  setApiKey: (key: string) => Promise<DesktopCredentialResult>;
  clearApiKey: () => Promise<DesktopCredentialStatus>;
  checkForUpdates: () => Promise<DesktopUpdateResult>;
  notify: (request: { title: string; body: string; path: string }) => Promise<boolean>;
  onNavigate: (callback: (path: string) => void) => () => void;
}

const FUNCTIONS = [
  "info",
  "getSettings",
  "saveSettings",
  "credentialStatus",
  "setApiKey",
  "clearApiKey",
  "checkForUpdates",
  "notify",
  "onNavigate",
] as const;

function isBridge(value: unknown): value is DesktopBridge {
  if (typeof value !== "object" || value === null) return false;
  const record = value as Record<string, unknown>;
  return record.version === 1 && FUNCTIONS.every((name) => typeof record[name] === "function");
}

/** The desktop bridge when running inside the desktop app, otherwise null. */
export function desktopBridge(): DesktopBridge | null {
  if (typeof window === "undefined") return null;
  const value: unknown = (window as unknown as Record<string, unknown>).worldnexusDesktop;
  return isBridge(value) ? value : null;
}
