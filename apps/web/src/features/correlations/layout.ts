/* Radial layout for the knowledge graph: the requested event in the middle, its
   neighbours on an inner ring, second-degree events on an outer ring. Pure. */

export interface Point {
  x: number;
  y: number;
}

export const VIEW = { width: 640, height: 420 } as const;
const CENTER: Point = { x: VIEW.width / 2, y: VIEW.height / 2 };
const RINGS = [0, 120, 180] as const;

export function radialLayout(
  nodes: readonly { event_id: string; depth: number }[],
): Map<string, Point> {
  const positions = new Map<string, Point>();
  const byDepth = new Map<number, string[]>();
  for (const node of nodes) {
    const depth = Math.min(Math.max(node.depth, 0), 2);
    byDepth.set(depth, [...(byDepth.get(depth) ?? []), node.event_id]);
  }
  for (const [depth, ids] of byDepth) {
    const radius = RINGS[depth] ?? RINGS[2];
    if (radius === 0) {
      ids.forEach((id) => positions.set(id, CENTER));
      continue;
    }
    // Offset the outer ring by half a step so its nodes sit between inner ones.
    const offset = depth === 2 ? Math.PI / Math.max(ids.length, 1) : 0;
    ids.forEach((id, i) => {
      const angle = -Math.PI / 2 + offset + (2 * Math.PI * i) / ids.length;
      positions.set(id, {
        x: Math.round(CENTER.x + radius * Math.cos(angle)),
        y: Math.round(CENTER.y + radius * Math.sin(angle)),
      });
    });
  }
  return positions;
}

/** The segment between two node centres, shortened so it starts and ends at the circles. */
export function edgeSegment(from: Point, to: Point, radius: number): [Point, Point] {
  const dx = to.x - from.x;
  const dy = to.y - from.y;
  const length = Math.hypot(dx, dy) || 1;
  const ux = dx / length;
  const uy = dy / length;
  return [
    { x: from.x + ux * radius, y: from.y + uy * radius },
    { x: to.x - ux * (radius + 4), y: to.y - uy * (radius + 4) },
  ];
}

export function truncate(text: string, max: number): string {
  return text.length <= max ? text : `${text.slice(0, max - 1).trimEnd()}…`;
}
