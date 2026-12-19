/**
 * The current value of a design token (a CSS custom property on <html>), for
 * code that cannot use utility classes, such as WebGL materials. Falls back
 * when the property is unset (tests, very old browsers).
 */
export function readCssVar(name: `--${string}`, fallback = "#808080"): string {
  if (typeof document === "undefined") return fallback;
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}
