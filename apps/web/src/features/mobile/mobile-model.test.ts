import { renderHook, act } from "@testing-library/react";
import { createLocalStore, useLocalStore } from "@/lib/local-store";
import type { Watchlist } from "@/features/overview";
import { alertStart, countLabel, markSeen, MAX_LOOKBACK_MS, parseSeen } from "./alerts";
import type { WatchlistAlert } from "./api";
import {
  clampLatitude,
  clusterName,
  clusterPoints,
  wrapLongitude,
  type MapPoint,
} from "./clusters";
import { isLowPowerDevice } from "./device";
import { describeSearch, feedFilters, hasNarrowing, parseFeedState } from "./filters";
import { newAlertMessages } from "./notifications";

/* Pure helpers of the mobile companion. All values are test input. */

const NOW = new Date("2026-12-22T12:00:00Z");

function list(id: string, overrides: Partial<Watchlist> = {}): Watchlist {
  return { id, name: `List ${id}`, search: "", createdAt: "2026-12-20T00:00:00Z", ...overrides };
}

function point(id: string, lat: number, lon: number, overrides: Partial<MapPoint> = {}): MapPoint {
  return {
    id,
    lat,
    lon,
    title: `Fixture ${id}`,
    category: "weather",
    severity: "minor",
    occurredAt: "2026-12-22T10:00:00Z",
    placeName: null,
    ...overrides,
  };
}

describe("feed filters", () => {
  it("reads the overview and global parameters", () => {
    const state = parseFeedState(
      new URLSearchParams("cat=weather&sev=severe&region=europe&range=7d&country=JP&cat=BAD!"),
    );
    expect(state).toEqual({
      categories: ["weather"],
      severities: ["severe"],
      region: "europe",
      range: "7d",
      country: "JP",
    });
    expect(hasNarrowing(state)).toBe(true);
  });

  it("builds API filters ending now", () => {
    const filters = feedFilters(parseFeedState(new URLSearchParams("range=1h&country=IN")), NOW);
    expect(filters.start).toBe("2026-12-22T11:00:00.000Z");
    expect(filters.countries).toEqual(["IN"]);
    expect(filters.bbox).toBeUndefined();
  });

  it("defaults to the last 24 hours of the whole world", () => {
    const state = parseFeedState(new URLSearchParams());
    expect(state.range).toBe("24h");
    expect(hasNarrowing(state)).toBe(false);
  });

  it("describes saved searches", () => {
    expect(describeSearch("", (s) => s)).toBe("All events");
    expect(describeSearch("cat=weather&country=JP", () => "Weather")).toBe("Weather · JP");
  });
});

describe("watchlist alerts", () => {
  it("parses seen times and drops malformed entries", () => {
    expect(parseSeen('{"a":"2026-12-21T00:00:00Z","b":5,"c":"nope"}')).toEqual({
      a: "2026-12-21T00:00:00Z",
    });
    expect(parseSeen("[1]")).toEqual({});
    expect(parseSeen("{oops")).toEqual({});
    expect(parseSeen(null)).toEqual({});
  });

  it("starts at last seen, else at creation, never more than 30 days back", () => {
    expect(alertStart(list("a"), { a: "2026-12-21T06:00:00Z" }, NOW)).toBe(
      "2026-12-21T06:00:00.000Z",
    );
    expect(alertStart(list("a"), {}, NOW)).toBe("2026-12-20T00:00:00.000Z");
    const old = list("a", { createdAt: "2025-01-01T00:00:00Z" });
    expect(alertStart(old, {}, NOW)).toBe(new Date(NOW.getTime() - MAX_LOOKBACK_MS).toISOString());
  });

  it("marks lists seen and forgets deleted ones", () => {
    const next = markSeen(
      { gone: "2026-12-01T00:00:00Z", b: "2026-12-01T00:00:00Z" },
      ["a"],
      ["a", "b"],
      NOW,
    );
    expect(next).toEqual({ a: NOW.toISOString(), b: "2026-12-01T00:00:00Z" });
  });

  it("labels capped counts", () => {
    expect(countLabel(3, false)).toBe("3");
    expect(countLabel(20, true)).toBe("20+");
  });

  it("notifies only when a count grows after the first observation", () => {
    const previous = new Map<string, number>();
    const alert = (count: number): WatchlistAlert => ({
      list: list("a", { name: "Storms" }),
      count,
      more: false,
      newestTitle: null,
      status: "success",
    });
    expect(newAlertMessages([alert(2)], previous)).toEqual([]);
    expect(newAlertMessages([alert(2)], previous)).toEqual([]);
    expect(newAlertMessages([alert(5)], previous)).toEqual([
      { id: "a", body: '5 new events in "Storms"' },
    ]);
    expect(newAlertMessages([{ ...alert(9), status: "error" }], previous)).toEqual([]);
  });
});

describe("globe clusters", () => {
  it("groups points by grid cell, busiest first, with the worst severity", () => {
    const clusters = clusterPoints([
      point("1", 35.1, 139.1, { severity: "severe", placeName: "Tokyo" }),
      point("2", 35.4, 139.6, { placeName: "Tokyo", occurredAt: "2026-12-22T11:00:00Z" }),
      point("3", -33.9, 18.4),
    ]);
    expect(clusters).toHaveLength(2);
    const [tokyo] = clusters;
    expect(tokyo?.points.map((p) => p.id)).toEqual(["2", "1"]);
    expect(tokyo?.severity).toBe("severe");
    expect(tokyo && clusterName(tokyo)).toBe("2 events near Tokyo");
  });

  it("averages longitudes across the antimeridian", () => {
    const [cluster] = clusterPoints([point("1", 0, 179.5), point("2", 0, 179.9)], 10);
    expect(cluster?.lon).toBeCloseTo(179.7, 5);
  });

  it("wraps longitudes and clamps latitudes", () => {
    expect(wrapLongitude(190)).toBe(-170);
    expect(wrapLongitude(-190)).toBe(170);
    expect(clampLatitude(120)).toBe(80);
    expect(clampLatitude(-95)).toBe(-80);
  });
});

describe("device hints", () => {
  it("treats Save-Data and very few cores as low power", () => {
    const nav = (extra: object) => ({ hardwareConcurrency: 8, ...extra }) as unknown as Navigator;
    expect(isLowPowerDevice(nav({}))).toBe(false);
    expect(isLowPowerDevice(nav({ connection: { saveData: true } }))).toBe(true);
    expect(isLowPowerDevice(nav({ hardwareConcurrency: 2 }))).toBe(true);
  });
});

describe("local store", () => {
  it("shares one value between components and persists it", () => {
    const store = createLocalStore("test.store", (raw) => (raw ? (JSON.parse(raw) as number) : 0));
    const a = renderHook(() => useLocalStore(store));
    const b = renderHook(() => useLocalStore(store));
    act(() => {
      store.set((n) => n + 1);
    });
    expect(a.result.current).toBe(1);
    expect(b.result.current).toBe(1);
    expect(window.localStorage.getItem("test.store")).toBe("1");
  });

  it("keeps the new value for this visit when storage is full", () => {
    window.localStorage.setItem("test.full", "1");
    const store = createLocalStore("test.full", (raw) => (raw ? (JSON.parse(raw) as number) : 0));
    const hook = renderHook(() => useLocalStore(store));
    const full = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("full", "QuotaExceededError");
    });
    act(() => {
      store.set((n) => n + 1);
    });
    expect(hook.result.current).toBe(2);
    full.mockRestore();
    // A later write that fits is persisted again.
    act(() => {
      store.set((n) => n + 1);
    });
    expect(hook.result.current).toBe(3);
    expect(window.localStorage.getItem("test.full")).toBe("3");
  });
});
