/**
 * A random id for something kept in this browser, such as a watchlist.
 * `crypto.randomUUID` exists only on HTTPS and localhost pages, so it is missing
 * when a phone opens the app at http://<LAN address>; `getRandomValues` is not.
 */
export function randomId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}
