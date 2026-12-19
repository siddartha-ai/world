/**
 * Every stored earthquake of magnitude 5+ from the last 30 days, following cursors.
 *
 *   node --experimental-strip-types examples/earthquakes.ts
 */
import { WorldNexus } from "../src/index.js";

const client = new WorldNexus({ apiUrl: process.env.WORLDNEXUS_API_URL });
const since = new Date(Date.now() - 30 * 24 * 3600 * 1000);

for await (const quake of client.earthquakes.iterate({ minMagnitude: 5, since, maxItems: 5000 })) {
  console.log(quake.occurred_at, quake.earthquake.magnitude, quake.title);
}
