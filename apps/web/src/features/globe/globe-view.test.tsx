import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { GlobeView, type GlobeColors, type GlobeMarker } from "./globe-view";

/*
 * globe.gl needs WebGL, which jsdom lacks. These tests replace it with a
 * recorder that keeps the last value passed to each setter and the
 * handlers, so the wrapper's contract can be checked: what it draws, what it
 * reports, how it honours reduced motion and what it disposes.
 */

type Handler = (value: object | null) => void;

class FakeGlobe {
  static instances: FakeGlobe[] = [];
  readonly calls = new Map<string, unknown[]>();
  readonly controlsObj = {
    autoRotate: false,
    enableDamping: true,
    autoRotateSpeed: 0,
    addEventListener: vi.fn(),
  };
  readonly rendererObj = {
    setPixelRatio: vi.fn(),
    dispose: vi.fn(),
    forceContextLoss: vi.fn(),
  };
  readonly material = { color: { set: vi.fn() } };
  pov = { lat: 0, lng: 0, altitude: 2.4 };
  readonly pauseAnimation = vi.fn();
  readonly resumeAnimation = vi.fn();
  readonly _destructor = vi.fn();

  constructor(readonly mount: HTMLElement) {
    FakeGlobe.instances.push(this);
    mount.appendChild(document.createElement("canvas"));
    return new Proxy(this, {
      get(target, prop, receiver) {
        if (typeof prop !== "string" || prop in target) {
          return Reflect.get(target, prop, receiver) as unknown;
        }
        return (...args: unknown[]) => {
          target.calls.set(prop, args);
          return receiver as unknown;
        };
      },
    });
  }

  renderer() {
    return this.rendererObj;
  }
  controls() {
    return this.controlsObj;
  }
  globeMaterial(...args: unknown[]) {
    if (args.length) {
      this.calls.set("globeMaterial", args);
      return this;
    }
    return this.material;
  }
  pointOfView(...args: unknown[]) {
    if (args.length === 0) return this.pov;
    this.calls.set("pointOfView", args);
    this.pov = { ...this.pov, ...(args[0] as object) };
    return this;
  }

  last(name: string): unknown {
    return this.calls.get(name)?.[0];
  }
}

vi.mock("globe.gl", () => ({ default: FakeGlobe }));
vi.mock("./webgl", () => ({ supportsWebGL: () => true }));

class StubObserver {
  observe() {}
  disconnect() {}
}

beforeAll(() => {
  vi.stubGlobal("ResizeObserver", StubObserver);
  vi.stubGlobal("IntersectionObserver", StubObserver);
});
afterAll(() => {
  vi.unstubAllGlobals();
});
beforeEach(() => {
  FakeGlobe.instances = [];
});

const colors: GlobeColors = {
  background: "#000",
  ocean: "#111",
  land: "#222",
  border: "#333",
  atmosphere: "#444",
  selection: "#fff",
};

const markers: GlobeMarker[] = [
  { id: "a", lat: 10, lon: 20, color: "#f00", radius: 0.4, altitude: 0.01 },
  { id: "b", lat: -5, lon: 100, color: "#0f0", radius: 0.4, altitude: 0.02 },
];

async function renderGlobe(props: Partial<Parameters<typeof GlobeView>[0]> = {}) {
  const view = render(
    <GlobeView
      markers={markers}
      colors={colors}
      reducedMotion={false}
      label="Event globe"
      renderTooltip={(id) => `Tooltip ${id}`}
      {...props}
    />,
  );
  await waitFor(() => {
    expect(FakeGlobe.instances).toHaveLength(1);
  });
  const globe = FakeGlobe.instances[0] as FakeGlobe;
  await waitFor(() => {
    expect(globe.calls.has("pointsData")).toBe(true);
  });
  return { ...view, globe };
}

describe("GlobeView", () => {
  it("draws exactly the markers it is given and labels the region", async () => {
    const { globe } = await renderGlobe();
    expect((globe.last("pointsData") as GlobeMarker[]).map((m) => m.id)).toEqual(["a", "b"]);
    expect(screen.getByRole("region", { name: "Event globe" })).toBeInTheDocument();
    expect(globe.mount.querySelector("canvas")).toHaveAttribute("aria-hidden", "true");
  });

  it("highlights the selected marker", async () => {
    const { globe } = await renderGlobe({ selectedId: "b" });
    const colorOf = globe.last("pointColor") as (m: GlobeMarker) => string;
    expect(colorOf(markers[0] as GlobeMarker)).toBe("#f00");
    expect(colorOf(markers[1] as GlobeMarker)).toBe("#fff");
  });

  it("reports marker clicks and hovers, and shows an escaped tooltip", async () => {
    const onMarkerClick = vi.fn();
    const onMarkerHover = vi.fn();
    const { globe } = await renderGlobe({
      onMarkerClick,
      onMarkerHover,
      renderTooltip: () => "<b>not markup</b>",
    });
    act(() => {
      (globe.last("onPointHover") as Handler)(markers[1] as GlobeMarker);
    });
    expect(onMarkerHover).toHaveBeenCalledWith("b");
    expect(screen.getByRole("tooltip")).toHaveTextContent("<b>not markup</b>");
    act(() => {
      (globe.last("onPointClick") as Handler)(markers[1] as GlobeMarker);
    });
    expect(onMarkerClick).toHaveBeenCalledWith("b");
    act(() => {
      (globe.last("onPointHover") as Handler)(null);
    });
    expect(onMarkerHover).toHaveBeenLastCalledWith(null);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("auto-rotates and animates only without reduced motion", async () => {
    const moving = await renderGlobe();
    expect(moving.globe.controlsObj.autoRotate).toBe(true);
    expect(moving.globe.last("pointsTransitionDuration")).toBe(250);
    moving.unmount();
    FakeGlobe.instances = [];

    const still = await renderGlobe({ reducedMotion: true });
    expect(still.globe.controlsObj.autoRotate).toBe(false);
    expect(still.globe.controlsObj.enableDamping).toBe(false);
    expect(still.globe.last("pointsTransitionDuration")).toBe(0);
  });

  it("flies to a requested target, instantly under reduced motion", async () => {
    const { globe, rerender } = await renderGlobe({ reducedMotion: true });
    rerender(
      <GlobeView
        markers={markers}
        colors={colors}
        reducedMotion
        label="Event globe"
        flyTo={{ lat: 5, lon: 6, altitude: 1, key: "x" }}
      />,
    );
    await waitFor(() => {
      expect(globe.calls.get("pointOfView")).toEqual([{ lat: 5, lng: 6, altitude: 1 }, 0]);
    });
  });

  it("rotates and zooms from the keyboard and reports the new altitude", async () => {
    const onAltitudeChange = vi.fn();
    const { globe } = await renderGlobe({ onAltitudeChange, reducedMotion: true });
    const region = screen.getByRole("region", { name: "Event globe" });
    fireEvent.keyDown(region, { key: "ArrowRight" });
    expect(globe.pov.lng).toBe(20);
    fireEvent.keyDown(region, { key: "+" });
    expect(onAltitudeChange).toHaveBeenCalledWith(expect.closeTo(1.8, 5));
  });

  it("releases every rendering resource on unmount", async () => {
    const { globe, unmount } = await renderGlobe();
    unmount();
    expect(globe._destructor).toHaveBeenCalled();
    expect(globe.rendererObj.dispose).toHaveBeenCalled();
    expect(globe.rendererObj.forceContextLoss).toHaveBeenCalled();
    expect(globe.mount.childElementCount).toBe(0);
  });
});
