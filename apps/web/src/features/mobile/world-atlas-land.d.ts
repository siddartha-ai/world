// world-atlas ships TopoJSON without type declarations (docs/data-sources/natural-earth.md).
declare module "world-atlas/land-110m.json" {
  import type { GeometryCollection, Topology } from "topojson-specification";
  const topology: Topology<{ land: GeometryCollection }>;
  export default topology;
}
