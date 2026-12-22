import { APP_ORIGIN, type NotificationRequest } from "../shared/contract.js";

/* Checks on everything that crosses from the renderer or the web into the main process. */

const MAX_PATH = 512;
const MAX_TITLE = 120;
const MAX_BODY = 400;
// eslint-disable-next-line no-control-regex -- matching control characters is the point
const CONTROL = /[\u0000-\u001f\u007f]/;
// eslint-disable-next-line no-control-regex -- as above
const CONTROLS = /[\u0000-\u001f\u007f]+/g;

/** An in-app path such as "/countries/JP?days=30": no scheme, host or backslashes. */
export function isAppPath(value: unknown): value is string {
  return (
    typeof value === "string" &&
    value.length <= MAX_PATH &&
    value.startsWith("/") &&
    !value.startsWith("//") &&
    !value.includes("\\") &&
    !CONTROL.test(value)
  );
}

/** True for pages served by the app itself. */
export function isAppUrl(url: string): boolean {
  try {
    const parsed = new URL(url);
    return `${parsed.protocol}//${parsed.host}` === APP_ORIGIN;
  } catch {
    return false;
  }
}

/** Links that may be handed to the system browser: http(s) only, no embedded credentials. */
export function isSafeExternalUrl(url: string): boolean {
  try {
    const parsed = new URL(url);
    return (
      (parsed.protocol === "https:" || parsed.protocol === "http:") &&
      !parsed.username &&
      !parsed.password
    );
  } catch {
    return false;
  }
}

function clean(value: unknown, max: number): string | null {
  if (typeof value !== "string") return null;
  const text = value.replace(CONTROLS, " ").trim();
  if (!text) return null;
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

export function parseNotification(value: unknown): NotificationRequest | null {
  if (typeof value !== "object" || value === null) return null;
  const record = value as Record<string, unknown>;
  const title = clean(record.title, MAX_TITLE);
  const body = clean(record.body, MAX_BODY);
  if (title === null || body === null || !isAppPath(record.path)) return null;
  return { title, body, path: record.path };
}
