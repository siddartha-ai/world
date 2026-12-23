import { expect, test } from "@playwright/test";
import { clickAGlobeEventMarker, openAtCaptureTime } from "./support";

/*
 * The critical user journeys from the testing strategy (docs/testing.md), on
 * the seeded database: real GDELT 2.0 events recorded on 2026-12-18, ingested and
 * analysed by the normal pipeline (no language model). Assertions name places
 * that are in that recording (Kyiv, Ukraine), never made-up values.
 */

const GDELT = "GDELT 2.0 Event Database";

test("1. opens the global dashboard", async ({ page }) => {
  await openAtCaptureTime(page, "/");

  await expect(page.getByRole("heading", { level: 1, name: "Global Overview" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Time range" })).toHaveValue("24h");
  await expect(page.getByRole("region", { name: /^Globe showing \d+ events$/ })).toBeVisible();
  await expect(page.getByText(`Sources: ${GDELT}`, { exact: false })).toBeVisible();
  const briefing = page.getByRole("list", { name: "Notable events" });
  await expect(briefing.getByRole("link", { name: GDELT }).first()).toBeVisible();
});

test("2. loads real event data from the API", async ({ page, request }) => {
  const response = await request.get("/api/v1/events", { params: { limit: "5" } });
  expect(response.ok()).toBe(true);
  const body = (await response.json()) as {
    data: { items: { title: string; source: { slug: string; name: string } }[] };
  };
  expect(body.data.items.length).toBeGreaterThan(0);
  for (const item of body.data.items) {
    expect(item.source).toMatchObject({ slug: "gdelt-events", name: GDELT });
  }

  await openAtCaptureTime(page, "/?view=list");
  const table = page.getByRole("table", { name: "Events on the globe" });
  await expect(table.getByRole("row", { name: /Fight in Kyiv/ }).first()).toBeVisible();
  const footer = page.getByText(/^\d+ events$/);
  await expect(footer).toBeVisible();
  expect(Number((await footer.innerText()).split(" ")[0])).toBeGreaterThan(0);
});

test("3 and 4. selects a globe marker and opens the event details", async ({ page }) => {
  // Software WebGL: each look at the globe (a screenshot) can take seconds.
  test.slow();
  await page.emulateMedia({ reducedMotion: "reduce" });
  await openAtCaptureTime(page, "/");

  const eventId = await clickAGlobeEventMarker(page);
  expect(eventId).toMatch(/^[0-9a-f-]{36}$/);

  // The details shown are those the API holds for the clicked marker's event.
  const stored = await page.request.get(`/api/v1/events/${eventId}`);
  expect(stored.ok()).toBe(true);
  const { data } = (await stored.json()) as {
    data: { title: string; article: { headline: string } | null };
  };
  const details = page.getByRole("dialog", { name: /Event details/ });
  await expect(details).toBeVisible();
  await expect(
    details.getByRole("heading", { name: data.article?.headline ?? data.title }),
  ).toBeVisible();
  await expect(details.getByText(/^Source records \(\d+\)$/)).toBeVisible();
  await expect(details.getByText(GDELT).first()).toBeVisible();
});

test("5. filters events by country", async ({ page }) => {
  await openAtCaptureTime(page, "/?view=list");
  const table = page.getByRole("table", { name: "Events on the globe" });
  await expect(table.getByRole("row", { name: /United States/ }).first()).toBeVisible();

  await page.getByRole("button", { name: /^Country: / }).click();
  await page.getByRole("combobox", { name: "Search countries" }).fill("Ukraine");
  await page.getByRole("option", { name: /Ukraine/ }).click();

  await expect(page).toHaveURL(/[?&]country=UA/);
  const rows = table.getByRole("rowgroup").nth(1).getByRole("row");
  await expect(rows.first()).toContainText("Ukraine");
  for (const row of await rows.all()) {
    await expect(row).toContainText("Ukraine");
  }
  await expect(table.getByRole("row", { name: /United States/ })).toHaveCount(0);
});

test("6. searches for an event", async ({ page }) => {
  await openAtCaptureTime(page, "/live");

  await page.getByRole("searchbox", { name: "Search event titles and descriptions" }).fill("Kyiv");
  await page.getByRole("search").getByRole("button", { name: "Search" }).click();

  await expect(page).toHaveURL(/[?&]q=Kyiv/);
  const rows = page
    .getByRole("table", { name: "Events" })
    .getByRole("rowgroup")
    .nth(1)
    .getByRole("row");
  await expect(rows.first()).toContainText("Kyiv");
  for (const row of await rows.all()) {
    await expect(row).toContainText("Kyiv");
  }
  await rows
    .first()
    .getByRole("link", { name: /^Ukraine again strikes Crimean Bridge/ })
    .click();
  await expect(page).toHaveURL(/\/events\/[0-9a-f-]{36}/);
  // The article's headline leads; the source's own coding is shown as such.
  await expect(
    page.getByRole("heading", { name: /^Ukraine again strikes Crimean Bridge/ }),
  ).toBeVisible();
  await expect(page.getByText(/Filed automatically as “Fight in Kyiv/)).toBeVisible();
  await expect(page.getByRole("link", { name: /^Read the full article/ })).toBeVisible();
  await expect(page.getByText(/^Source records \(\d+\)$/)).toBeVisible();
  // Every event offers video searches, worded as unchecked.
  await expect(page.getByRole("link", { name: /^Google Videos/ })).toBeVisible();
  await expect(page.getByText(/may not show this event/)).toBeVisible();
});

test("7. opens source evidence for a cited record", async ({ page }) => {
  await openAtCaptureTime(page, "/ai-intelligence");

  await page.getByLabel("Question").fill("Fighting in Kyiv this year");
  await page.getByRole("button", { name: "Ask" }).click();

  const answer = page.getByRole("region", { name: "Answer" });
  await expect(answer).toBeVisible();
  const sources = answer.getByRole("region", { name: "Sources" });
  const first = sources.getByRole("listitem").first();
  await expect(first).toContainText(GDELT);
  await expect(first.getByRole("link", { name: /Open source/ })).toHaveAttribute(
    "href",
    /^https:\/\//,
  );

  await first.getByRole("button", { name: "Evidence" }).click();
  const evidence = page.getByRole("dialog", { name: "Evidence" });
  await expect(evidence).toBeVisible();
  await expect(evidence.getByText(GDELT).first()).toBeVisible();
});

test("8. generates a grounded intelligence summary", async ({ page }) => {
  await openAtCaptureTime(page, "/ai-intelligence");

  await page.getByLabel("Question").fill("What happened in Israel this year?");
  await page.getByRole("button", { name: "Ask" }).click();

  const answer = page.getByRole("region", { name: "Answer" });
  await expect(answer).toBeVisible();
  // No language model is configured for the e2e stack: the summary quotes passages.
  await expect(answer.getByText("Matching passages, no model")).toBeVisible();
  const citations = answer.getByRole("link", { name: /^Source P\d+$/ });
  expect(await citations.count()).toBeGreaterThan(0);
  const sourceItems = answer.getByRole("region", { name: "Sources" }).getByRole("listitem");
  expect(await sourceItems.count()).toBeGreaterThanOrEqual(1);
  await expect(answer.getByRole("region", { name: "Limitations" })).toContainText(
    "No language model",
  );
});

test("9. navigates to country intelligence", async ({ page }) => {
  await openAtCaptureTime(page, "/");

  await page.getByRole("link", { name: "Country Intelligence" }).click();
  await expect(page).toHaveURL(/\/countries(\?|$)/);
  // Profile windows are counted back from the server's clock, so take a year.
  const year = page.getByRole("group", { name: "Period" }).getByRole("button", { name: "1Y" });
  await year.click();
  await expect(year).toHaveAttribute("aria-pressed", "true");
  await expect(page).toHaveURL(/[?&]days=365/);
  await page
    .getByRole("link", { name: /^Ukraine/ })
    .first()
    .click();

  await expect(page).toHaveURL(/\/countries\/UA\?days=365/);
  await expect(page.getByRole("heading", { level: 1, name: "Ukraine" })).toBeVisible();
  const recent = page.getByRole("region", { name: "Recent news and events" });
  await expect(recent.getByText(/Fight in Kyiv/).first()).toBeVisible();
  await expect(recent.getByText(GDELT).first()).toBeVisible();
});

test("12. reads the headlines of a domain page", async ({ page }) => {
  await openAtCaptureTime(page, "/infrastructure");

  await expect(page.getByRole("heading", { level: 1, name: "Infrastructure" })).toBeVisible();
  const headlines = page.getByRole("list", { name: "Headlines" });
  const outage = headlines.getByRole("listitem").filter({ hasText: "Nigeria faces widespread" });
  await expect(outage).toContainText("Listed for “electricity outage”");
  await expect(outage.getByRole("link")).toHaveAttribute("href", /rockymounttelegram\.com/);
  await expect(page.getByRole("link", { name: /via the GDELT Project/ })).toBeVisible();

  // Another domain, from the sidebar: no section says "Soon" any more.
  const sidebar = page.getByRole("complementary", { name: "Sidebar" });
  await expect(sidebar.getByText("Soon")).toHaveCount(0);
  await sidebar.getByRole("link", { name: "Finance" }).click();
  await expect(page).toHaveURL(/\/finance/);
  await expect(headlines.getByText(/Bank of Japan raises rates/)).toBeVisible();
});
