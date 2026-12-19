/**
 * Search recent events and print them with credits.
 *
 *   WORLDNEXUS_API_URL=http://localhost:8000 node --experimental-strip-types examples/search-events.ts flood IN
 *
 * (Inside this repo the import below resolves to the source; in your project
 * import from "worldnexus-sdk".)
 */
import { WorldNexus, WorldNexusError } from "../src/index.js";

const [query = "earthquake", country] = process.argv.slice(2);
const client = new WorldNexus({
  apiUrl: process.env.WORLDNEXUS_API_URL,
  apiKey: process.env.WORLDNEXUS_API_KEY,
});

try {
  const since = new Date(Date.now() - 7 * 24 * 3600 * 1000);
  const page = await client.events.search({
    query,
    countries: country ? [country] : undefined,
    since,
    limit: 20,
  });
  if (page.items.length === 0) {
    console.log("Nothing stored matches (that does not mean nothing happened).");
  }
  for (const event of page.items) {
    console.log(event.occurred_at, event.severity.level, event.country?.code ?? "--", event.title);
  }
  for (const source of page.sources)
    console.log(`Source: ${source.attribution} (${source.license})`);
} catch (error) {
  if (error instanceof WorldNexusError) {
    console.error(`WorldNexus: ${error.message}`);
    process.exitCode = 1;
  } else {
    throw error;
  }
}
