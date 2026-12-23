/*
 * Builds src/features/globe/assets/country-labels.json from the bundled Natural
 * Earth 1:50m countries: node scripts/build-country-labels.mjs (in apps/web).
 *
 * Each entry is [name, lat, lon, room]: the point of the country's largest
 * landmass that is farthest from its edge, and that distance in degrees. Run it
 * again when world-atlas is updated. See docs/data-sources/natural-earth.md.
 */
import { writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { geoArea, geoAzimuthalEqualArea, geoCentroid } from "d3-geo";
import { feature } from "topojson-client";

const atlas = createRequire(import.meta.url)("world-atlas/countries-50m.json");
const DEG = Math.PI / 180;

/** Natural Earth's map abbreviations, written out, and one renamed country. */
const FULL_NAMES = {
  "Antigua and Barb.": "Antigua and Barbuda",
  "Bosnia and Herz.": "Bosnia and Herzegovina",
  "Br. Indian Ocean Ter.": "British Indian Ocean Territory",
  "British Virgin Is.": "British Virgin Islands",
  "Cayman Is.": "Cayman Islands",
  "Central African Rep.": "Central African Republic",
  Congo: "Republic of the Congo",
  "Cook Is.": "Cook Islands",
  "Dem. Rep. Congo": "DR Congo",
  "Dominican Rep.": "Dominican Republic",
  "Eq. Guinea": "Equatorial Guinea",
  eSwatini: "Eswatini",
  "Faeroe Is.": "Faroe Islands",
  "Falkland Is.": "Falkland Islands",
  "Fr. Polynesia": "French Polynesia",
  "Fr. S. Antarctic Lands": "French Southern Territories",
  Macedonia: "North Macedonia",
  "Marshall Is.": "Marshall Islands",
  "N. Cyprus": "Northern Cyprus",
  "N. Mariana Is.": "Northern Mariana Islands",
  "Pitcairn Is.": "Pitcairn Islands",
  "S. Geo. and the Is.": "South Georgia and the South Sandwich Islands",
  "S. Sudan": "South Sudan",
  "Solomon Is.": "Solomon Islands",
  "St-Barthélemy": "Saint Barthélemy",
  "St-Martin": "Saint Martin",
  "St. Kitts and Nevis": "Saint Kitts and Nevis",
  "St. Pierre and Miquelon": "Saint Pierre and Miquelon",
  "St. Vin. and Gren.": "Saint Vincent and the Grenadines",
  "São Tomé and Principe": "São Tomé and Príncipe",
  "Turks and Caicos Is.": "Turks and Caicos Islands",
  "U.S. Virgin Is.": "U.S. Virgin Islands",
  "United States of America": "United States",
  "W. Sahara": "Western Sahara",
  "Wallis and Futuna Is.": "Wallis and Futuna",
};

/** Not countries or inhabited territories: a glacier, reefs and uninhabited islands. */
const LEFT_OUT = new Set([
  "Ashmore and Cartier Is.",
  "Heard I. and McDonald Is.",
  "Indian Ocean Ter.",
  "Siachen Glacier",
]);

/** Signed distance from a point to a polygon's edge: positive inside. */
function clearance(rings, x, y) {
  let inside = false;
  let best = Infinity;
  for (const ring of rings) {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i, i += 1) {
      const [ax, ay] = ring[i];
      const [bx, by] = ring[j];
      if (ay > y !== by > y && x < ((bx - ax) * (y - ay)) / (by - ay) + ax) inside = !inside;
      const [dx, dy] = [bx - ax, by - ay];
      const along = ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy || 1);
      const t = Math.max(0, Math.min(1, along));
      best = Math.min(best, Math.hypot(ax + t * dx - x, ay + t * dy - y));
    }
  }
  return inside ? best : -best;
}

/** The roomiest point of a polygon, by repeatedly refining a grid. */
function roomiest(coordinates) {
  const polygon = { type: "Polygon", coordinates };
  const [lon, lat] = geoCentroid(polygon);
  // Equal-area plane around the country, in degrees.
  const project = geoAzimuthalEqualArea()
    .rotate([-lon, -lat])
    .scale(1 / DEG)
    .translate([0, 0])
    .precision(0);
  const rings = coordinates.map((ring) => ring.map((point) => project(point)));
  const xs = rings[0].map((p) => p[0]);
  const ys = rings[0].map((p) => p[1]);
  let [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  let best = { x: 0, y: 0, room: -Infinity };
  for (let pass = 0; pass < 5; pass += 1) {
    const [w, h] = [(x1 - x0) / 24, (y1 - y0) / 24];
    for (let i = 0; i <= 24; i += 1) {
      for (let j = 0; j <= 24; j += 1) {
        const [x, y] = [x0 + i * w, y0 + j * h];
        const room = clearance(rings, x, y);
        if (room > best.room) best = { x, y, room };
      }
    }
    [x0, x1, y0, y1] = [best.x - w, best.x + w, best.y - h, best.y + h];
  }
  return { point: project.invert([best.x, best.y]), room: best.room };
}

const round = (value, digits) => Number(value.toFixed(digits));
const labels = feature(atlas, atlas.objects.countries)
  .features.filter((country) => !LEFT_OUT.has(country.properties.name))
  .map(({ geometry, properties }) => {
    const polygons = geometry.type === "Polygon" ? [geometry.coordinates] : geometry.coordinates;
    const area = (coordinates) => geoArea({ type: "Polygon", coordinates });
    const largest = polygons.reduce((a, b) => (area(b) > area(a) ? b : a));
    const { point, room } = roomiest(largest);
    const name = FULL_NAMES[properties.name] ?? properties.name;
    return [name, round(point[1], 2), round(point[0], 2), round(Math.max(room, 0), 2)];
  })
  .sort((a, b) => b[3] - a[3] || a[0].localeCompare(b[0], "en"));

const path = new URL("../src/features/globe/assets/country-labels.json", import.meta.url);
writeFileSync(path, `[\n${labels.map((label) => `  ${JSON.stringify(label)}`).join(",\n")}\n]\n`);
console.log(`${String(labels.length)} labels`);
