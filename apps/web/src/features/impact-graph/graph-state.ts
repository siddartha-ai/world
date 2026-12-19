/*
 * The impact graph the user has built so far, grown one expansion at a time. Pure.
 *
 * Each node remembers which node's expansion added it (its parent), so collapsing a
 * node removes exactly the branch it opened. Positions are placed once, on a ring
 * around the parent facing away from the grandparent, and never move afterwards, so
 * expanding never rearranges what the user is looking at.
 */
import type { ImpactEdge, ImpactExpansion, ImpactNode } from "./api";

export const MAX_NODES = 200;
const RING = 260;
const RING_STEP = 70;
const PER_RING = 12;
const MIN_GAP = 250; // arc length between neighbouring nodes (a node is 208 px wide)

export interface GraphNode {
  node: ImpactNode;
  x: number;
  y: number;
  parent: string | null;
  expanded: boolean;
  /** Neighbours the API says exist, and the cursor for the next page (hubs only). */
  total: number | null;
  nextCursor: string | null;
}

export interface GraphState {
  root: string | null;
  nodes: Record<string, GraphNode>;
  edges: Record<string, ImpactEdge>;
  /** Neighbours left out because the graph reached MAX_NODES. */
  dropped: number;
}

export const EMPTY: GraphState = { root: null, nodes: {}, edges: {}, dropped: 0 };

/** Positions for children `startIndex`..`startIndex + count` around (cx, cy): rings of up
    to PER_RING, wide enough that neighbouring nodes do not overlap; a child of a non-root
    node fans out over 200 degrees facing away from its parent (`from`). */
export function ringPositions(
  cx: number,
  cy: number,
  from: { x: number; y: number } | null,
  count: number,
  startIndex = 0,
): { x: number; y: number }[] {
  const away = from ? Math.atan2(cy - from.y, cx - from.x) : -Math.PI / 2;
  const spread = from ? (200 * Math.PI) / 180 : 2 * Math.PI;
  const end = startIndex + count;
  const out: { x: number; y: number }[] = [];
  for (let i = startIndex; i < end; i += 1) {
    const ring = Math.floor(i / PER_RING);
    const slot = i % PER_RING;
    const inRing = Math.min(PER_RING, end - ring * PER_RING);
    const gaps = from ? Math.max(1, inRing - 1) : inRing;
    const step = spread / gaps;
    const radius = Math.max(RING + ring * RING_STEP, (MIN_GAP * gaps) / spread);
    const stagger = ring % 2 === 1 ? step / 2 : 0;
    const angle = from
      ? inRing === 1
        ? away
        : away - spread / 2 + slot * step + stagger
      : away + slot * step + stagger;
    out.push({
      x: Math.round(cx + radius * Math.cos(angle)),
      y: Math.round(cy + radius * Math.sin(angle)),
    });
  }
  return out;
}

function childCount(state: GraphState, id: string): number {
  return Object.values(state.nodes).filter((n) => n.parent === id).length;
}

/** Add an expansion of `expansion.center` (the root when the graph is empty). */
export function addExpansion(state: GraphState, expansion: ImpactExpansion): GraphState {
  const nodes = { ...state.nodes };
  const centerId = expansion.center.id;
  const existing = nodes[centerId];
  const center: GraphNode = existing
    ? { ...existing, node: expansion.center }
    : {
        node: expansion.center,
        x: 0,
        y: 0,
        parent: null,
        expanded: false,
        total: null,
        nextCursor: null,
      };
  const grand = center.parent ? nodes[center.parent] : undefined;
  const fresh = expansion.nodes.filter((n) => !(n.id in nodes) && n.id !== centerId);
  const room = Math.max(0, MAX_NODES - Object.keys(nodes).length - (existing ? 0 : 1));
  const added = fresh.slice(0, room);
  const positions = ringPositions(
    center.x,
    center.y,
    grand ? { x: grand.x, y: grand.y } : null,
    added.length,
    existing ? childCount(state, centerId) : 0,
  );
  nodes[centerId] = {
    ...center,
    expanded: true,
    total: expansion.total_neighbors,
    nextCursor: expansion.next_cursor,
  };
  added.forEach((node, i) => {
    const at = positions[i] ?? { x: center.x, y: center.y };
    nodes[node.id] = {
      node,
      x: at.x,
      y: at.y,
      parent: centerId,
      expanded: false,
      total: null,
      nextCursor: null,
    };
  });
  const edges = { ...state.edges };
  for (const edge of expansion.edges) {
    if (edge.source in nodes && edge.target in nodes) edges[edge.id] = edge;
  }
  return {
    root: state.root ?? centerId,
    nodes,
    edges,
    dropped: state.dropped + (fresh.length - added.length),
  };
}

/** Every node opened (directly or further down) by `id`'s expansions. */
export function descendants(state: GraphState, id: string): Set<string> {
  const out = new Set<string>();
  const queue = [id];
  while (queue.length > 0) {
    const current = queue.shift();
    for (const [key, n] of Object.entries(state.nodes)) {
      if (n.parent === current && !out.has(key)) {
        out.add(key);
        queue.push(key);
      }
    }
  }
  return out;
}

/** Remove the branch `id` opened; `id` itself stays, collapsed. */
export function collapse(state: GraphState, id: string): GraphState {
  const target = state.nodes[id];
  if (!target) return state;
  const gone = descendants(state, id);
  const nodes: Record<string, GraphNode> = {};
  for (const [key, n] of Object.entries(state.nodes)) {
    if (!gone.has(key)) nodes[key] = n;
  }
  nodes[id] = { ...target, expanded: false, total: null, nextCursor: null };
  const edges: Record<string, ImpactEdge> = {};
  for (const [key, e] of Object.entries(state.edges)) {
    if (e.source in nodes && e.target in nodes) edges[key] = e;
  }
  return { ...state, nodes, edges };
}

export interface Filters {
  classes: ReadonlySet<string>;
  groups: ReadonlySet<string>;
}

/** Edges that pass the filters, and the nodes still connected (the root always stays). */
export function visible(
  state: GraphState,
  filters: Filters,
  relationGroup: (relation: string) => string,
): { nodes: GraphNode[]; edges: ImpactEdge[] } {
  const edges = Object.values(state.edges).filter(
    (e) => filters.classes.has(e.evidence_class) && filters.groups.has(relationGroup(e.relation)),
  );
  const shown = new Set<string>(state.root ? [state.root] : []);
  for (const e of edges) {
    shown.add(e.source);
    shown.add(e.target);
  }
  // A node the user expanded stays visible even if its edges are filtered out.
  for (const [key, n] of Object.entries(state.nodes)) if (n.expanded) shown.add(key);
  return { nodes: Object.values(state.nodes).filter((n) => shown.has(n.node.id)), edges };
}

/** Nodes whose label (or country code) contains the search text. */
export function search(state: GraphState, text: string): GraphNode[] {
  const needle = text.trim().toLowerCase();
  if (!needle) return [];
  return Object.values(state.nodes).filter(
    (n) =>
      n.node.label.toLowerCase().includes(needle) ||
      (n.node.country_code ?? "").toLowerCase() === needle,
  );
}
