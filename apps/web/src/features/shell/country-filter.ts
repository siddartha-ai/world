import type { Country } from "./api";

/** Accent- and case-insensitive comparison key. */
function fold(value: string): string {
  return value.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
}

/**
 * Countries matching `query` by name or code. Exact code matches come first,
 * then names that start with the query, then names that contain it.
 */
export function filterCountries(countries: readonly Country[], query: string): Country[] {
  const q = fold(query.trim());
  if (!q) return [...countries];
  const rank = (c: Country): number => {
    if (fold(c.code) === q || fold(c.alpha3) === q) return 0;
    const name = fold(c.name);
    if (name.startsWith(q)) return 1;
    if (name.includes(q)) return 2;
    return -1;
  };
  return countries
    .map((c) => ({ c, r: rank(c) }))
    .filter(({ r }) => r >= 0)
    .sort((a, b) => a.r - b.r)
    .map(({ c }) => c);
}
