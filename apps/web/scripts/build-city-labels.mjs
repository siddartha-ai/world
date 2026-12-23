/*
 * Builds src/features/globe/assets/city-labels.json from Natural Earth's 1:10m
 * populated places (public domain). Download the file, then in apps/web:
 *   node scripts/build-city-labels.mjs ne_10m_populated_places_simple.geojson
 * The release and address are in docs/data-sources/natural-earth.md.
 *
 * Each entry is [name, lat, lon, zoom]: the web-map zoom level from which
 * Natural Earth suggests showing the place, the most prominent places first.
 */
import { readFileSync, writeFileSync } from "node:fs";

/** The globe's closest view is about zoom 6.5 on a laptop. */
const MAX_ZOOM = 6.1;

const round = (value) => Number(value.toFixed(2));
const cities = JSON.parse(readFileSync(process.argv[2], "utf8"))
  .features.map((place) => place.properties)
  .filter((place) => place.min_zoom <= MAX_ZOOM && place.pop_max > 0)
  .sort((a, b) => a.min_zoom - b.min_zoom || b.pop_max - a.pop_max)
  .map((place) => [place.name, round(place.latitude), round(place.longitude), place.min_zoom]);

const path = new URL("../src/features/globe/assets/city-labels.json", import.meta.url);
writeFileSync(path, `[\n${cities.map((city) => `  ${JSON.stringify(city)}`).join(",\n")}\n]\n`);
console.log(`${String(cities.length)} cities`);
