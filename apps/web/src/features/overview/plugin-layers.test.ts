import { describe, expect, it } from "vitest";
import { isLayerActive, layerFilters, type PluginLayer } from "./plugin-layers";

const layer: PluginLayer = {
  plugin: "fixture-plugin",
  id: "fixture-plugin/severe",
  title: "FIXTURE",
  description: "FIXTURE layer",
  categories: ["natural-disaster", "weather"],
  severities: ["severe", "bogus"],
};

describe("plugin layers", () => {
  it("turns a layer into overview filters, dropping unknown severities", () => {
    expect(layerFilters(layer)).toEqual({
      categories: ["natural-disaster", "weather"],
      severities: ["severe"],
    });
  });

  it("is active only when the filters match exactly, in any order", () => {
    expect(
      isLayerActive(layer, { categories: ["weather", "natural-disaster"], severities: ["severe"] }),
    ).toBe(true);
    expect(isLayerActive(layer, { categories: ["weather"], severities: ["severe"] })).toBe(false);
    expect(
      isLayerActive(layer, { categories: ["natural-disaster", "weather"], severities: [] }),
    ).toBe(false);
  });
});
