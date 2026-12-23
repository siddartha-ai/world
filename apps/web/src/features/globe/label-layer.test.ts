import { PerspectiveCamera } from "three";
import { direction, facing, GLOBE_RADIUS, toScreen } from "./geometry";
import { createLabelLayer, mapLabels, Occupied, type LabelLayer } from "./label-layer";

const SIZE = 500;

function cameraAbove(lat: number, lon: number, altitude: number) {
  const camera = new PerspectiveCamera(50, 1, 1, 10_000);
  camera.position.copy(direction(lat, lon)).multiplyScalar(GLOBE_RADIUS * (1 + altitude));
  camera.lookAt(0, 0, 0);
  camera.updateMatrixWorld();
  return camera;
}

/** Draws one still frame and returns the names on it. */
function namesFrom(
  lat: number,
  lon: number,
  altitude: number,
  prepare?: (layer: LabelLayer) => void,
): string[] {
  const context = {
    clearRect: vi.fn(),
    setTransform: vi.fn(),
    beginPath: vi.fn(),
    arc: vi.fn(),
    strokeRect: vi.fn(),
    fillRect: vi.fn(),
    stroke: vi.fn(),
    fill: vi.fn(),
    strokeText: vi.fn(),
    fillText: vi.fn<(text: string, x: number, y: number) => void>(),
    measureText: (text: string) => ({ width: text.length * 7 }),
  };
  const canvas = document.createElement("canvas");
  canvas.getContext = (() => context) as unknown as typeof canvas.getContext;
  const layer = createLabelLayer(canvas);
  layer?.resize(SIZE, SIZE, 1);
  layer?.setMotion(false);
  if (layer) prepare?.(layer);
  layer?.draw(cameraAbove(lat, lon, altitude));
  return context.fillText.mock.calls.map(([text]) => text);
}

beforeAll(() => {
  Object.defineProperty(document, "fonts", {
    configurable: true,
    value: { ready: Promise.resolve() },
  });
});
afterAll(() => {
  Reflect.deleteProperty(document, "fonts");
});

describe("geometry", () => {
  it("puts the place under the camera in the middle of the view", () => {
    const camera = cameraAbove(30, 60, 1);
    const at = direction(30, 60);
    expect(facing(at, camera)).toBeCloseTo(1);
    const { x, y } = toScreen(at, camera, SIZE, SIZE);
    expect(x).toBeCloseTo(SIZE / 2);
    expect(y).toBeCloseTo(SIZE / 2);
    expect(facing(direction(-30, -120), camera)).toBeLessThan(0);
  });
});

describe("mapLabels", () => {
  it("names countries in capitals and full words, and cities as written", () => {
    const labels = mapLabels();
    const text = (kind: string) => labels.filter((l) => l.kind === kind).map((l) => l.text);
    expect(text("country")).toEqual(expect.arrayContaining(["INDIA", "NORTH MACEDONIA"]));
    expect(text("country").filter((name) => name.endsWith("."))).toEqual([]);
    expect(text("city")).toEqual(expect.arrayContaining(["Mumbai", "Paris"]));
  });

  it("puts each name inside its own part of the world", () => {
    const india = mapLabels().find((label) => label.text === "INDIA");
    expect(india?.at.angleTo(direction(22, 79))).toBeLessThan(0.15);
  });
});

describe("Occupied", () => {
  it("keeps the first of two overlapping names", () => {
    const occupied = new Occupied();
    const box = { x: 100, y: 100, width: 60, height: 12 };
    expect(occupied.take(box)).toBe(true);
    expect(occupied.take({ ...box, x: 130 })).toBe(false);
    expect(occupied.take({ ...box, y: 130 })).toBe(true);
  });
});

describe("createLabelLayer", () => {
  it("names large countries and world cities from afar, smaller ones up close", () => {
    const far = namesFrom(22, 79, 1.85);
    expect(far).toContain("INDIA");
    expect(far).not.toContain("BHUTAN");
    expect(far).not.toContain("Nagpur");
    expect(namesFrom(27.5, 90.4, 0.3)).toContain("BHUTAN");
    expect(namesFrom(21, 79, 0.3)).toContain("Nagpur");
  });

  it("leaves out names on the far side", () => {
    expect(namesFrom(22, 79, 1.85)).not.toContain("BRAZIL");
  });
});

describe("live things on the label layer", () => {
  it("writes the weather under the city it was measured for, and nowhere else", () => {
    const weather = [
      { lat: 48.9, lon: 2.3, text: "4°C, Fog" },
      { lat: 10, lon: -30, text: "no city here" },
    ];
    const names = namesFrom(48.9, 2.3, 0.5, (layer) => {
      layer.setWeather(weather);
    });
    expect(names[names.indexOf("Paris") + 1]).toBe("4°C, Fog");
    expect(names).not.toContain("no city here");
    const cleared = namesFrom(48.9, 2.3, 0.5, (layer) => {
      layer.setWeather(weather);
      layer.setWeather(null);
    });
    expect(cleared).toContain("Paris");
    expect(cleared).not.toContain("4°C, Fog");
  });

  it("shows the station with its height on the near side only", () => {
    const at = (offset: number) => new Date(Date.now() + offset).toISOString();
    const track = [
      { at: at(-60_000), lat: 10, lon: 20, altitude_km: 420 },
      { at: at(60_000), lat: 12, lon: 24, altitude_km: 420 },
    ];
    const from = (lat: number, lon: number) =>
      namesFrom(lat, lon, 1.5, (layer) => {
        layer.setStation(track);
      });
    expect(from(11, 22)).toContain("Space station · 420 km");
    expect(from(-11, -158)).not.toContain("Space station · 420 km");
  });
});
