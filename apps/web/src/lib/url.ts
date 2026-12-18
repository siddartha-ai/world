/**
 * Returns `value` if it is an absolute http(s) URL, else null. Source data is
 * untrusted: never put a `javascript:` or other scheme into an href.
 */
export function safeHttpUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : null;
  } catch {
    return null;
  }
}
