import { describe, expect, it } from "vitest";
import type { ImpactEdge, ImpactExpansion, ImpactNode } from "./api";
import {
  EMPTY,
  MAX_NODES,
  addExpansion,
  collapse,
  descendants,
  ringPositions,
  search,
  visible,
} from "./graph-state";
import { relationGroup } from "./labels";

// Test input only: invented nodes and edges shaped like the API's.
function node(id: string, label: string, kind: ImpactNode["kind"] = "event"): ImpactNode {
  return { id, kind, label, entity_type: null, country_code: null, event: null };
}

function edge(
  id: string,
  source: string,
  target: string,
  relation: string,
  cls: string,
): ImpactEdge {
  return {
    id,
    source,
    target,
    relation,
    evidence_class: cls as ImpactEdge["evidence_class"],
    label: null,
    confidence: 0.5,
    explanation: "FIXTURE",
    quote: null,
    sources: [],
    evaluated_at: null,
  };
}

function expansion(
  center: ImpactNode,
  nodes: ImpactNode[],
  edges: ImpactEdge[],
  extra: Partial<ImpactExpansion> = {},
): ImpactExpansion {
  return {
    center,
    nodes,
    edges,
    total_neighbors: nodes.length,
    next_cursor: null,
    generated_at: "2026-01-20T12:00:00Z",
    ...extra,
  };
}

const A = node("event:a", "FIXTURE: Quake");
const B = node("event:b", "FIXTURE: Power cut");
const UA = node("country:UA", "Fixtureland", "country");
const ENERGY = node("industry:energy", "energy", "industry");

const first = expansion(
  A,
  [B, UA],
  [
    edge("c1", "event:a", "event:b", "infrastructure_disruption", "direct"),
    edge("l1", "event:a", "country:UA", "located_in", "direct"),
  ],
);

describe("impact graph state", () => {
  it("starts from the first expansion's centre and places neighbours around it", () => {
    const g = addExpansion(EMPTY, first);
    expect(g.root).toBe("event:a");
    expect(Object.keys(g.nodes).sort()).toEqual(["country:UA", "event:a", "event:b"]);
    expect(g.nodes["event:a"]).toMatchObject({ x: 0, y: 0, expanded: true, parent: null });
    expect(g.nodes["event:b"]?.parent).toBe("event:a");
    expect(Object.keys(g.edges)).toHaveLength(2);
  });

  it("grows a branch without moving existing nodes and collapses exactly that branch", () => {
    const g1 = addExpansion(EMPTY, first);
    const before = g1.nodes["event:b"];
    const g2 = addExpansion(
      g1,
      expansion(B, [A, ENERGY], [edge("m1", "event:b", "industry:energy", "mentions", "direct")]),
    );
    expect(g2.nodes["event:b"]).toMatchObject({ x: before?.x, y: before?.y, expanded: true });
    expect(g2.nodes["industry:energy"]?.parent).toBe("event:b");
    expect(g2.nodes["event:a"]?.parent).toBeNull(); // already there: not re-parented
    expect([...descendants(g2, "event:a")].sort()).toEqual([
      "country:UA",
      "event:b",
      "industry:energy",
    ]);

    const g3 = collapse(g2, "event:b");
    expect(g3.nodes["industry:energy"]).toBeUndefined();
    expect(g3.edges.m1).toBeUndefined();
    expect(g3.nodes["event:b"]?.expanded).toBe(false);
    expect(g3.edges.c1).toBeDefined();
  });

  it("filters edges by evidence class and relation group, hiding orphaned nodes", () => {
    const g = addExpansion(
      EMPTY,
      expansion(
        A,
        [B, UA],
        [
          edge("c1", "event:a", "event:b", "co_located", "inferred"),
          edge("l1", "event:a", "country:UA", "located_in", "direct"),
        ],
      ),
    );
    const all = new Set(["direct", "inferred", "hypothetical"]);
    const groups = new Set(["correlation", "link", "mentions", "location"]);
    expect(visible(g, { classes: all, groups }, relationGroup).edges).toHaveLength(2);
    const direct = visible(g, { classes: new Set(["direct"]), groups }, relationGroup);
    expect(direct.edges.map((e) => e.id)).toEqual(["l1"]);
    expect(direct.nodes.map((n) => n.node.id).sort()).toEqual(["country:UA", "event:a"]);
    const noCountries = visible(g, { classes: all, groups: new Set(["link"]) }, relationGroup);
    expect(noCountries.nodes.map((n) => n.node.id).sort()).toEqual(["event:a", "event:b"]);
  });

  it("searches labels and country codes", () => {
    const g = addExpansion(EMPTY, first);
    expect(search(g, "power").map((n) => n.node.id)).toEqual(["event:b"]);
    expect(search(g, "  ")).toEqual([]);
  });

  it("stops at the node limit and counts what it left out", () => {
    const many = Array.from({ length: MAX_NODES + 5 }, (_, i) =>
      node(`event:${String(i)}`, `FIXTURE ${String(i)}`),
    );
    const g = addExpansion(EMPTY, expansion(A, many, []));
    expect(Object.keys(g.nodes)).toHaveLength(MAX_NODES);
    expect(g.dropped).toBe(6);
  });

  it("gives every child its own position", () => {
    const spots = ringPositions(0, 0, null, 30).map((p) => `${String(p.x)},${String(p.y)}`);
    expect(new Set(spots).size).toBe(30);
    const away = ringPositions(300, 0, { x: 0, y: 0 }, 5);
    // Children of a node fan out away from its parent.
    expect(away.every((p) => p.x > 150)).toBe(true);
  });
});
