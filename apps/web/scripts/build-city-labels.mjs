/*
 * Builds src/lib/city-labels.json from Natural Earth's 1:10m
 * populated places (public domain). Download the file, then in apps/web:
 *   node scripts/build-city-labels.mjs ne_10m_populated_places_simple.geojson
 * The release and address are in docs/data-sources/natural-earth.md.
 *
 * Each entry is [name, lat, lon, zoom]: the web-map zoom level from which
 * Natural Earth suggests showing the place, the most prominent places first.
 * Towns of 1,000 people or more also carry their country, [..., country]: events
 * are placed relative to those, not to weather stations and outposts.
 */
import { readFileSync, writeFileSync } from "node:fs";

/** The globe's closest view is about zoom 6.5 on a laptop. */
const MAX_ZOOM = 6.1;

/** Fewest people for a place to be named as the nearest city. */
const MIN_TOWN = 1000;
const SHORT_NAMES = { "United States of America": "United States" };

const round = (value) => Number(value.toFixed(2));
const cities = JSON.parse(readFileSync(process.argv[2], "utf8"))
  .features.map((place) => place.properties)
  .filter((place) => place.min_zoom <= MAX_ZOOM && place.pop_max > 0)
  .sort((a, b) => a.min_zoom - b.min_zoom || b.pop_max - a.pop_max)
  .map((place) => [
    place.name,
    round(place.latitude),
    round(place.longitude),
    place.min_zoom,
    ...(place.pop_max >= MIN_TOWN ? [SHORT_NAMES[place.adm0name] ?? place.adm0name] : []),
  ]);

const path = new URL("../src/lib/city-labels.json", import.meta.url);
writeFileSync(path, `[\n${cities.map((city) => `  ${JSON.stringify(city)}`).join(",\n")}\n]\n`);
console.log(`${String(cities.length)} cities`);
