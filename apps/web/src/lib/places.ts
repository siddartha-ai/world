/*
 * Where a point lies, from Natural Earth's cities and coasts (public domain,
 * docs/data-sources/natural-earth.md). Downloaded when first asked for.
 */

const DEG = Math.PI / 180;
const EARTH_RADIUS_KM = 6371;
const COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"] as const;
/** The 1:50m coasts are generalized: closer to land than this, don't call a point "at sea". */
const COAST_MARGIN_DEG = 0.25;

/** Only towns have a country (scripts/build-city-labels.mjs). */
type CityRow = [name: string, lat: number, lon: number, zoom: number, country?: string];

export interface NearestCity {
  name: string;
  country: string;
  distanceKm: number;
  /** Which way the point lies from the city. */
  bearing: (typeof COMPASS)[number];
}

function distanceKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const a =
    Math.sin(((lat2 - lat1) * DEG) / 2) ** 2 +
    Math.cos(lat1 * DEG) * Math.cos(lat2 * DEG) * Math.sin(((lon2 - lon1) * DEG) / 2) ** 2;
  return 2 * EARTH_RADIUS_KM * Math.asin(Math.min(1, Math.sqrt(a)));
}

function bearing(lat1: number, lon1: number, lat2: number, lon2: number) {
  const dLon = (lon2 - lon1) * DEG;
  const y = Math.sin(dLon) * Math.cos(lat2 * DEG);
  const x =
    Math.cos(lat1 * DEG) * Math.sin(lat2 * DEG) -
    Math.sin(lat1 * DEG) * Math.cos(lat2 * DEG) * Math.cos(dLon);
  const degrees = (Math.atan2(y, x) / DEG + 360) % 360;
  return COMPASS[Math.round(degrees / 45) % 8] ?? "N";
}

/** The closest of the globe's cities. Many smaller towns are not in the list. */
export async function nearestCity(lat: number, lon: number): Promise<NearestCity | null> {
  const cities = (await import("./city-labels.json")).default as CityRow[];
  let closest: CityRow | null = null;
  let distance = Infinity;
  for (const city of cities) {
    if (city[4] === undefined) continue;
    const km = distanceKm(city[1], city[2], lat, lon);
    if (km < distance) [closest, distance] = [city, km];
  }
  return closest?.[4]
    ? {
        name: closest[0],
        country: closest[4],
        distanceKm: distance,
        bearing: bearing(closest[1], closest[2], lat, lon),
      }
    : null;
}

/** Whether a point is clearly at sea: neither it nor its surroundings (about 25 km) are land. */
export async function isAtSea(lat: number, lon: number): Promise<boolean> {
  const [{ geoCircle, geoContains }, topojson, atlas] = await Promise.all([
    import("d3-geo"),
    import("topojson-client"),
    import("world-atlas/countries-50m.json"),
  ]);
  const land = topojson.feature(atlas.default, atlas.default.objects.land);
  const around = geoCircle().center([lon, lat]).radius(COAST_MARGIN_DEG).precision(45)();
  const points = [[lon, lat], ...(around.coordinates[0] ?? [])] as [number, number][];
  return !points.some((point) => geoContains(land, point));
}
