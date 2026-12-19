import type { KeyboardEvent } from "react";
import { cn } from "@/lib/utils";
import type { CorrelationEdge, CorrelationNode } from "./api";
import { CORRELATION_LABELS, categoryName, labelStyle, relationName } from "./labels";
import { VIEW, edgeSegment, radialLayout, truncate, type Point } from "./layout";

const NODE_RADIUS = 14;

/**
 * The knowledge graph drawn as SVG: events are circles, correlations are arrows from the
 * driver to the exposed event. Each label has its own line pattern as well as colour.
 * Nodes are keyboard-reachable buttons; the list view next to it carries the same data.
 */
export function CorrelationGraph({
  nodes,
  edges,
  centerId,
  selectedId,
  onSelect,
}: {
  nodes: CorrelationNode[];
  edges: CorrelationEdge[];
  centerId: string;
  selectedId: string | undefined;
  onSelect: (eventId: string) => void;
}) {
  const positions = radialLayout(nodes);
  const labelKeys = Object.keys(CORRELATION_LABELS);
  return (
    <svg
      viewBox={`0 0 ${String(VIEW.width)} ${String(VIEW.height)}`}
      role="group"
      aria-label={`Knowledge graph: ${String(nodes.length)} events, ${String(edges.length)} correlations`}
      className="h-auto w-full rounded-md border border-border bg-surface-1"
    >
      <defs>
        {labelKeys.map((key) => (
          <marker
            key={key}
            id={`arrow-${key}`}
            viewBox="0 0 10 10"
            refX="9"
            refY="5"
            markerWidth="9"
            markerHeight="9"
            markerUnits="userSpaceOnUse"
            orient="auto-start-reverse"
            className={labelStyle(key).colorClass}
          >
            <path d="M 0 0 L 10 5 L 0 10 z" fill="currentColor" />
          </marker>
        ))}
      </defs>
      <g aria-hidden="true">
        {edges.map((edge) => {
          const from = positions.get(edge.from_event_id);
          const to = positions.get(edge.to_event_id);
          if (!from || !to) return null;
          const [start, end] = edgeSegment(from, to, NODE_RADIUS);
          const style = labelStyle(edge.label);
          const touchesSelection =
            selectedId !== undefined &&
            (edge.from_event_id === selectedId || edge.to_event_id === selectedId);
          return (
            <line
              key={edge.id}
              x1={start.x}
              y1={start.y}
              x2={end.x}
              y2={end.y}
              stroke="currentColor"
              strokeWidth={touchesSelection ? style.width + 1 : style.width}
              strokeDasharray={style.dash}
              strokeOpacity={edge.is_active && !edge.expired ? 1 : 0.45}
              markerEnd={CORRELATION_LABELS[edge.label] ? `url(#arrow-${edge.label})` : undefined}
              className={style.colorClass}
            >
              <title>
                {`${style.label}: ${relationName(edge.relation_type)} (${String(Math.round(edge.confidence * 100))}%)`}
              </title>
            </line>
          );
        })}
      </g>
      {nodes.map((node) => {
        const point = positions.get(node.event_id);
        if (!point) return null;
        const isCenter = node.event_id === centerId;
        const isSelected = node.event_id === selectedId;
        const select = () => {
          onSelect(node.event_id);
        };
        const onKeyDown = (event: KeyboardEvent<SVGGElement>) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            select();
          }
        };
        const caption = captionPlacement(point, isCenter);
        return (
          <g
            key={node.event_id}
            role="button"
            tabIndex={0}
            aria-pressed={isSelected}
            aria-label={`${node.title}, ${categoryName(node.category)}${
              isCenter ? ", the event you opened" : ""
            }`}
            onClick={select}
            onKeyDown={onKeyDown}
            className="cursor-pointer outline-none [&:focus-visible>circle]:stroke-focus-ring"
          >
            <circle
              cx={point.x}
              cy={point.y}
              r={isCenter ? NODE_RADIUS + 4 : NODE_RADIUS}
              strokeWidth={isSelected ? 3 : 1.5}
              className={cn(
                isCenter
                  ? "fill-accent-subtle stroke-accent"
                  : "fill-surface-3 stroke-border-strong",
                isSelected && "stroke-foreground",
              )}
            />
            <text
              x={point.x}
              y={point.y + 4}
              textAnchor="middle"
              className="pointer-events-none fill-foreground-muted text-xs font-medium"
            >
              {categoryName(node.category).slice(0, 2).toUpperCase()}
            </text>
            <text
              x={caption.x}
              y={caption.y}
              textAnchor={caption.anchor}
              className="fill-foreground text-xs"
            >
              {truncate(node.title, caption.anchor === "middle" ? 30 : 18)}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

/** Where a node's title goes: beside nodes left or right of the centre, above or below
    the others, so neighbouring captions do not run into each other. */
function captionPlacement(
  point: Point,
  isCenter: boolean,
): { x: number; y: number; anchor: "start" | "middle" | "end" } {
  const gap = NODE_RADIUS + 6;
  const dx = point.x - VIEW.width / 2;
  const dy = point.y - VIEW.height / 2;
  if (isCenter) return { x: point.x, y: point.y + gap + 16, anchor: "middle" };
  if (Math.abs(dx) > Math.abs(dy)) {
    return dx < 0
      ? { x: point.x - gap, y: point.y + 4, anchor: "end" }
      : { x: point.x + gap, y: point.y + 4, anchor: "start" };
  }
  return dy < 0
    ? { x: point.x, y: point.y - gap, anchor: "middle" }
    : { x: point.x, y: point.y + gap + 10, anchor: "middle" };
}

/** What each line pattern means; shown beside the graph. */
export function CorrelationLegend() {
  return (
    <ul className="flex flex-col gap-1" aria-label="Line patterns">
      {Object.entries(CORRELATION_LABELS).map(([key, style]) => (
        <li key={key} className="flex items-center gap-2 type-small text-foreground-muted">
          <svg width="36" height="8" aria-hidden="true" className={style.colorClass}>
            <line
              x1="0"
              y1="4"
              x2="36"
              y2="4"
              stroke="currentColor"
              strokeWidth={style.width}
              strokeDasharray={style.dash}
            />
          </svg>
          <span className="text-foreground">{style.label}</span>
          <span className="sr-only">: {style.help}</span>
        </li>
      ))}
    </ul>
  );
}
