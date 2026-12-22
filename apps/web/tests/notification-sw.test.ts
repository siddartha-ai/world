import { readFileSync } from "node:fs";
import { resolve } from "node:path";

/* The notification worker (public/notification-sw.js) run against a fake worker scope. */

const source = readFileSync(resolve(process.cwd(), "public/notification-sw.js"), "utf8");
const ORIGIN = "https://worldnexus.test";

interface FakeClient {
  url: string;
  navigate: (url: string) => Promise<FakeClient | null>;
  focus: () => Promise<void>;
}

async function tap(clients: FakeClient[]) {
  const handlers = new Map<string, (event: unknown) => void>();
  const openWindow = vi.fn(() => Promise.resolve(null));
  const scope = {
    location: { origin: ORIGIN },
    skipWaiting: vi.fn(),
    clients: { matchAll: () => Promise.resolve(clients), openWindow, claim: vi.fn() },
    addEventListener: (type: string, handler: (event: unknown) => void) => {
      handlers.set(type, handler);
    },
  };
  // eslint-disable-next-line @typescript-eslint/no-implied-eval -- runs our own file as the browser would
  const run = new Function("self", source) as (self: unknown) => void;
  run(scope);
  let done: Promise<unknown> = Promise.resolve();
  handlers.get("notificationclick")?.({
    notification: { close: vi.fn() },
    waitUntil: (promise: Promise<unknown>) => {
      done = promise;
    },
  });
  await done;
  return openWindow;
}

function client(path: string, controlled: boolean): FakeClient {
  const fake: FakeClient = {
    url: `${ORIGIN}${path}`,
    navigate: vi.fn(() =>
      controlled
        ? Promise.resolve(fake)
        : Promise.reject(new TypeError("not the client's active service worker")),
    ),
    focus: vi.fn(() => Promise.resolve()),
  };
  return fake;
}

describe("notification worker", () => {
  it("moves an open page under /m/ to the alerts", async () => {
    const open = client("/m/saved", true);
    const openWindow = await tap([open]);
    expect(open.navigate).toHaveBeenCalledWith(`${ORIGIN}/m/alerts`);
    expect(open.focus).toHaveBeenCalled();
    expect(openWindow).not.toHaveBeenCalled();
  });

  it("opens the alerts when the open page is outside its scope, such as the feed at /m", async () => {
    const openWindow = await tap([client("/m", false)]);
    expect(openWindow).toHaveBeenCalledWith(`${ORIGIN}/m/alerts`);
  });

  it("opens the alerts when nothing is open", async () => {
    const openWindow = await tap([]);
    expect(openWindow).toHaveBeenCalledWith(`${ORIGIN}/m/alerts`);
  });
});
