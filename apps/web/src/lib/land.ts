import type { GeoPermissibleObjects } from "d3-geo";
import { useEffect, useState } from "react";

export type Land = GeoPermissibleObjects;
let landCache: Promise<Land> | null = null;

/** Natural Earth land at 1:110m, downloaded once per visit and only when a map is shown. */
function loadLand(): Promise<Land> {
  landCache ??= Promise.all([import("topojson-client"), import("world-atlas/land-110m.json")]).then(
    ([topojson, atlas]) => topojson.feature(atlas.default, atlas.default.objects.land),
  );
  return landCache;
}

/** The world's land for flat and simple maps; null until it is loaded, or if it cannot be. */
export function useLand(): Land | null {
  const [land, setLand] = useState<Land | null>(null);
  useEffect(() => {
    let live = true;
    loadLand()
      .then((value) => {
        if (live) setLand(value);
      })
      .catch(() => {
        // Without the basemap the marks still show; a list beside each map has the same data.
      });
    return () => {
      live = false;
    };
  }, []);
  return land;
}
