import type { Schemas } from "@/lib/api";

type Precision = Schemas["LocationPrecision"];
type CountryMethod = Schemas["CountryMethod"];

export const PRECISION_LABELS: Record<Precision, string> = {
  exact: "Exact point",
  city: "City level",
  region: "Region level",
  country: "Country level",
};

/** How a country was determined, for "Country: India (from place name)". */
export const COUNTRY_METHOD_LABELS: Record<CountryMethod, string> = {
  source: "stated by the source",
  entity: "from a named entity",
  place_name: "from the place name",
  actor_code: "from an actor code",
  actor_name: "from an actor name",
  text: "named in the text",
};

/** "28.61° N, 77.21° E" */
export function formatCoordinates(lat: number, lon: number): string {
  const ns = lat >= 0 ? "N" : "S";
  const ew = lon >= 0 ? "E" : "W";
  return `${Math.abs(lat).toFixed(2)}° ${ns}, ${Math.abs(lon).toFixed(2)}° ${ew}`;
}

/** "M 5.1" style native severity, when the source gives one. */
export function formatNativeSeverity(severity: Schemas["SeverityOut"]): string | null {
  if (severity.native === null) return null;
  const value = Number(severity.native);
  const text = Number.isInteger(value) ? String(value) : value.toFixed(1);
  return severity.unit ? `${text} ${severity.unit}` : text;
}
