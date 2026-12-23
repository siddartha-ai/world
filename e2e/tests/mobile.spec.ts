import { devices, expect, test } from "@playwright/test";
import { openAtCaptureTime } from "./support";

/*
 * Journey 10 (docs/testing.md): the mobile companion at /m on a phone-sized
 * touch screen, on the same seeded GDELT recording as the other journeys.
 */

const { defaultBrowserType: _browser, ...pixel } = devices["Pixel 7"];
test.use({ ...pixel });

test("10. uses the mobile companion on a phone", async ({ page, context }) => {
  await openAtCaptureTime(page, "/m");

  // Feed: newest events, one tap to the details and back.
  const nav = page.getByRole("navigation", { name: "Mobile sections" });
  await expect(nav.getByRole("link", { name: "Feed" })).toHaveAttribute("aria-current", "page");
  const feed = page.getByRole("list", { name: "Events" });
  await expect(
    feed.getByRole("link", { name: /Ukraine again strikes Crimean Bridge/ }).first(),
  ).toBeVisible();
  await feed
    .getByRole("link", { name: /Ukraine again strikes Crimean Bridge/ })
    .first()
    .tap();
  await expect(page).toHaveURL(/\/m\/events\/[0-9a-f-]{36}$/);
  await expect(
    page.getByRole("heading", { name: /Ukraine again strikes Crimean Bridge/ }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Back" }).tap();
  await expect(page).toHaveURL(/\/m$/);

  // Simplified globe: an SVG (no WebGL canvas) whose clusters are also a list.
  await nav.getByRole("link", { name: "Map" }).tap();
  const globe = page.getByRole("group", { name: /^Globe with \d+ event clusters/ });
  await expect(globe).toBeVisible();
  expect(await page.locator("canvas").count()).toBe(0);
  await page.getByRole("region", { name: "Busiest areas" }).getByRole("button").first().tap();
  const cluster = page.getByRole("region", { name: /\d+ events? near/ });
  await expect(cluster.getByRole("link").first()).toBeVisible();

  // Search reaches countries; profiles use the server's clock, so take a year.
  await nav.getByRole("link", { name: "Search" }).tap();
  await page.getByRole("searchbox", { name: "Search events and countries" }).fill("Ukraine");
  await page
    .getByRole("region", { name: "Countries" })
    .getByRole("link", { name: "Ukraine" })
    .tap();
  await expect(page.getByRole("heading", { level: 1, name: "Ukraine" })).toBeVisible();
  await page
    .getByRole("group", { name: "Period" })
    .getByRole("button", { name: "Last year" })
    .tap();
  await expect(page.getByText("Recent news and events")).toBeVisible();

  // Watch the country, then find it under Saved and Alerts.
  await page.getByRole("button", { name: "Watch" }).tap();
  await nav.getByRole("link", { name: "Saved" }).tap();
  await expect(page.getByRole("link", { name: /Ukraine: last 7 days/ })).toBeVisible();

  await context.grantPermissions(["notifications"]);
  await page.getByRole("link", { name: /^Alerts/ }).tap();
  await expect(page.getByRole("heading", { level: 1, name: "Alerts" })).toBeVisible();
  await page.getByRole("button", { name: "Turn on notifications" }).tap();
  await expect(page.getByRole("button", { name: "Turn off notifications" })).toBeVisible();
  // The notification worker is registered for /m/ only and caches nothing.
  const scope = await page.evaluate(async () => {
    const registration = await navigator.serviceWorker.getRegistration("/m/");
    return registration?.scope ?? null;
  });
  expect(scope).toMatch(/\/m\/$/);

  // The desktop view is one tap away.
  await page.getByRole("link", { name: "Desktop view" }).tap();
  await expect(page.getByRole("heading", { level: 1, name: "Global Overview" })).toBeVisible();
});
