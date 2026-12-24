export interface Box {
  /** Centre. */
  x: number;
  y: number;
  width: number;
  height: number;
}

const GAP = 2;

/** Where the line from a box's centre towards a point leaves the box, just outside its border. */
function exit(box: Box, dx: number, dy: number): { x: number; y: number } {
  const scale = Math.min(
    dx === 0 ? Infinity : (box.width / 2 + GAP) / Math.abs(dx),
    dy === 0 ? Infinity : (box.height / 2 + GAP) / Math.abs(dy),
  );
  return { x: box.x + dx * scale, y: box.y + dy * scale };
}

/**
 * The straight line between two boxes, from border to border: it never crosses their
 * text, and its arrowhead stays visible. Null when the boxes touch or overlap.
 */
export function borderLine(from: Box, to: Box) {
  const dx = to.x - from.x;
  const dy = to.y - from.y;
  if (dx === 0 && dy === 0) return null;
  const start = exit(from, dx, dy);
  const end = exit(to, -dx, -dy);
  // Past each other: the end lies behind the start.
  if ((end.x - start.x) * dx + (end.y - start.y) * dy <= 0) return null;
  return { start, end };
}
