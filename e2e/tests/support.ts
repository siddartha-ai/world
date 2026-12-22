import { expect, type Locator, type Page } from "@playwright/test";

/**
 * When the recorded GDELT export used by the seed was captured (its lastupdate.txt
 * Date header). The browser clock starts here, so "the last 24 hours" means the
 * hours around the capture, whatever day the tests run on. Time then flows, so the
 * globe's animations still run.
 */
export const CAPTURED_AT = new Date("2026-12-18T12:00:00Z");

/**
 * Open `path` with the browser clock set to the capture day.
 *
 * The fake clock also replaces requestAnimationFrame with a plain 60 Hz timer, which
 * does not wait for the previous frame. Software WebGL draws a few frames a second, so
 * the globe's frames would pile up until a screenshot or a click takes minutes. Keep
 * the browser's own frame callbacks, which wait.
 */
export async function openAtCaptureTime(page: Page, path: string): Promise<void> {
  await page.addInitScript(() => {
    const frames = {
      requestAnimationFrame: window.requestAnimationFrame.bind(window),
      cancelAnimationFrame: window.cancelAnimationFrame.bind(window),
    };
    Object.defineProperty(window, "nativeFrames", { value: frames });
  });
  await page.clock.install({ time: CAPTURED_AT });
  // Init scripts run in the order they were added: this one follows the clock's.
  await page.addInitScript(() => {
    Object.assign(window, (window as unknown as { nativeFrames: object }).nativeFrames);
  });
  await page.goto(path);
  await page.clock.resume();
}

/** Screen points (relative to `area`) whose pixels look like a globe marker. */
async function markerCandidates(page: Page, area: Locator): Promise<[number, number][]> {
  const png = await area.screenshot();
  // Decode the screenshot in the page (no image library needed) and keep the
  // saturated blue pixels: Geopolitics markers, the only category in the seed.
  return page.evaluate(async (base64) => {
    const image = new Image();
    image.src = `data:image/png;base64,${base64}`;
    await image.decode();
    const canvas = document.createElement("canvas");
    canvas.width = image.width;
    canvas.height = image.height;
    const context = canvas.getContext("2d");
    if (!context) return [];
    context.drawImage(image, 0, 0);
    const { data } = context.getImageData(0, 0, canvas.width, canvas.height);
    // Group matching pixels into 8-pixel cells and return each cell's centre, so
    // every marker is tried once rather than pixel by pixel.
    const cells = new Map<string, { x: number; y: number; n: number }>();
    for (let y = 0; y < canvas.height; y += 2) {
      for (let x = 0; x < canvas.width; x += 2) {
        const i = (y * canvas.width + x) * 4;
        const red = data[i] ?? 0;
        const blue = data[i + 2] ?? 0;
        if (blue <= 200 || blue - red <= 100) continue;
        const key = `${String(Math.floor(x / 8))}:${String(Math.floor(y / 8))}`;
        const cell = cells.get(key) ?? { x: 0, y: 0, n: 0 };
        cells.set(key, { x: cell.x + x, y: cell.y + y, n: cell.n + 1 });
      }
    }
    return [...cells.values()]
      .sort((a, b) => b.n - a.n)
      .map((c): [number, number] => [Math.round(c.x / c.n), Math.round(c.y / c.n)]);
  }, png.toString("base64"));
}

/**
 * Click globe markers like a user: hover until the pointer turns into a hand over
 * a marker, click it, and repeat while clusters zoom in, until a single event is
 * selected. Returns the selected event's id from the page's URL.
 */
export async function clickAGlobeEventMarker(page: Page): Promise<string> {
  const selected = () => new URL(page.url()).searchParams.get("event");
  const mount = page.getByTestId("globe-mount");
  await expect(mount.locator("canvas")).toBeVisible();
  const tooltip = page.getByRole("tooltip");
  const overMarker = () => mount.evaluate((element) => element.style.cursor === "pointer");
  for (let round = 0; round < 8; round += 1) {
    // Let the camera settle after a zoom before reading the picture.
    await page.waitForTimeout(1500);
    const id = selected();
    if (id !== null) return id;
    const box = await mount.boundingBox();
    if (!box) throw new Error("the globe has no size");
    for (const [x, y] of await markerCandidates(page, mount)) {
      await page.mouse.move(box.x + x, box.y + y);
      // The globe picks what is under the pointer on its next frame: give it a moment.
      if (!(await becomes(overMarker, 600))) continue;
      const text = (await tooltip.count()) > 0 ? await tooltip.innerText() : "";
      await page.mouse.click(box.x + x, box.y + y);
      if (text.includes("Click to zoom in")) break; // a cluster: look again once zoomed
      if (selected() !== null || (await waitForEvent(page))) return selected() ?? "";
      break; // the globe moved under the pointer: look again
    }
  }
  throw new Error("no globe marker could be clicked through to a single event");
}

async function becomes(check: () => Promise<boolean>, timeout: number): Promise<boolean> {
  const deadline = Date.now() + timeout;
  do {
    if (await check()) return true;
    await new Promise((resolve) => setTimeout(resolve, 50));
  } while (Date.now() < deadline);
  return false;
}

async function waitForEvent(page: Page): Promise<boolean> {
  try {
    await page.waitForURL(/[?&]event=/, { timeout: 3000 });
    return true;
  } catch {
    return false;
  }
}
