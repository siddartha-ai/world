import { Mesh, type InstancedBufferGeometry, type Vector3 } from "three";
import { createGlobeScene } from "./globe-scene";
import type { GlobeMarker } from "./globe-view";

// jsdom has no 2D canvas, so the land mask is empty here; land.test.ts covers it.
vi.mock("./land", async (original) => ({
  ...(await original<typeof import("./land")>()),
  rasterizeLand: () => null,
}));

const markers: GlobeMarker[] = [
  { id: "a", lat: 0, lon: 90, color: "#ff0000", radius: 1, altitude: 0.1, pulse: true },
  { id: "b", lat: 90, lon: 0, color: "#00ff00", radius: 1, altitude: 0.2 },
];

function setup() {
  const scene = createGlobeScene(
    { type: "Sphere" },
    { type: "MultiLineString", coordinates: [[[179, 10], [-179, 10]]] }, // prettier-ignore
    1,
  );
  const markerLayers = () =>
    scene.layers.children
      .filter((c): c is Mesh<InstancedBufferGeometry> => c instanceof Mesh)
      .map((mesh) => mesh.geometry)
      .filter((geometry) => geometry.hasAttribute("aShape"));
  return { scene, markerLayers };
}

describe("createGlobeScene", () => {
  it("draws one instance per marker, in place, with its pulse and selection flags", () => {
    const { scene, markerLayers } = setup();
    scene.setMarkers(markers, "b");
    expect(markerLayers()).toHaveLength(2);
    for (const geometry of markerLayers()) {
      expect(geometry.instanceCount).toBe(2);
      const place = geometry.getAttribute("aDir");
      // globe.gl's axes: 90 degrees east is +x, the north pole is +y.
      expect(place.getX(0)).toBeCloseTo(1);
      expect(place.getY(1)).toBeCloseTo(1);
      const shape = geometry.getAttribute("aShape");
      expect([shape.getW(0), shape.getW(1)]).toEqual([1, 2]);
    }
    scene.setMarkers([], null);
    for (const geometry of markerLayers()) expect(geometry.instanceCount).toBe(0);
  });

  it("points the light at the sun", () => {
    const { scene } = setup();
    scene.setTime(Date.parse("2024-06-20T12:00:00Z"));
    const sun = scene.sphere.uniforms.uSun?.value as Vector3;
    // Noon UTC in June: overhead near Greenwich, in the northern hemisphere.
    expect(sun.z).toBeGreaterThan(0.9);
    expect(sun.y).toBeCloseTo(Math.sin((23.44 * Math.PI) / 180), 2);
  });

  it("draws borders the short way across the date line", () => {
    const { scene } = setup();
    const lines = scene.layers.children.find((c) => c.type === "LineSegments") as Mesh;
    const position = lines.geometry.getAttribute("position");
    for (let i = 0; i < position.count; i += 1) expect(position.getZ(i)).toBeLessThan(-90);
  });

  it("keeps its shapes out of hover and click tests", () => {
    const { scene } = setup();
    for (const layer of scene.layers.children) {
      expect(Object.hasOwn(layer, "raycast")).toBe(true);
    }
  });
});
