import "@xyflow/react/dist/base.css";
import "./impact-graph.css";
import {
  Background,
  BaseEdge,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  ReactFlow,
  getStraightPath,
  useInternalNode,
  type Edge,
  type EdgeProps,
  type Node,
  type NodeProps,
  type OnEdgesChange,
  type OnNodesChange,
} from "@xyflow/react";
import { Building2, CalendarClock, Factory, Flag, MapPin } from "lucide-react";
import { useCallback, useMemo, type ComponentType } from "react";
import { cn } from "@/lib/utils";
import { borderLine, type Box } from "./edge-ends";
import type { ImpactEdge } from "./api";
import type { GraphNode } from "./graph-state";
import { classStyle, kindLabel, relationLabel } from "./labels";

type NodeData = {
  item: GraphNode;
  matched: boolean;
  root: boolean;
  onExpand: (id: string) => void;
};
type FlowNode = Node<NodeData, "impact">;
type EdgeData = { edge: ImpactEdge };
type FlowEdge = Edge<EdgeData, "impact">;

const KIND_STYLE: Record<string, { icon: ComponentType<{ className?: string }>; tone: string }> = {
  event: { icon: CalendarClock, tone: "border-l-chart-1 [&_svg]:text-chart-1" },
  country: { icon: Flag, tone: "border-l-chart-2 [&_svg]:text-chart-2" },
  industry: { icon: Factory, tone: "border-l-chart-3 [&_svg]:text-chart-3" },
  entity: { icon: Building2, tone: "border-l-chart-4 [&_svg]:text-chart-4" },
};

function ImpactNodeView({ data, selected }: NodeProps<FlowNode>) {
  const { item, matched, root, onExpand } = data;
  const kind = KIND_STYLE[item.node.kind] ?? KIND_STYLE.event;
  const Icon =
    item.node.kind === "entity" && item.node.entity_type === "location" ? MapPin : kind?.icon;
  return (
    <div
      onDoubleClick={() => {
        onExpand(item.node.id);
      }}
      className={cn(
        "flex w-52 items-start gap-2 rounded-md border border-l-4 border-border bg-surface-2 px-2 py-1.5 text-left shadow-sm",
        kind?.tone,
        selected && "border-accent ring-2 ring-accent",
        matched && !selected && "ring-2 ring-warning",
        root && "bg-surface-3",
      )}
    >
      <Handle type="target" position={Position.Top} className="opacity-0" isConnectable={false} />
      {Icon ? <Icon className="mt-0.5 size-4 shrink-0" aria-hidden="true" /> : null}
      <div className="min-w-0 flex-1">
        <p className="line-clamp-2 text-xs font-medium text-foreground">{item.node.label}</p>
        <p className="type-small text-foreground-muted">
          {kindLabel(item.node.kind, item.node.entity_type)}
          {item.expanded ? " · expanded" : ""}
        </p>
      </div>
      <Handle
        type="source"
        position={Position.Bottom}
        className="opacity-0"
        isConnectable={false}
      />
    </div>
  );
}

function box(node: ReturnType<typeof useInternalNode>): Box | null {
  if (!node) return null;
  const { x, y } = node.internals.positionAbsolute;
  const { width = 0, height = 0 } = node.measured;
  return { x: x + width / 2, y: y + height / 2, width, height };
}

/** A straight line between two nodes, patterned by evidence class. */
function ImpactEdgeView({ source, target, data, selected, markerEnd }: EdgeProps<FlowEdge>) {
  const from = box(useInternalNode(source));
  const to = box(useInternalNode(target));
  if (!from || !to || !data) return null;
  const line = borderLine(from, to);
  if (!line) return null;
  const [path] = getStraightPath({
    sourceX: line.start.x,
    sourceY: line.start.y,
    targetX: line.end.x,
    targetY: line.end.y,
  });
  const style = classStyle(data.edge.evidence_class);
  const width = 1 + 2 * (data.edge.confidence ?? 0.3);
  return (
    <BaseEdge
      path={path}
      markerEnd={markerEnd}
      style={{
        stroke: selected ? "var(--accent)" : style.strokeVar,
        strokeDasharray: style.dash,
        strokeWidth: selected ? width + 1.5 : width,
      }}
      interactionWidth={16}
    />
  );
}

const nodeTypes = { impact: ImpactNodeView };
const edgeTypes = { impact: ImpactEdgeView };

/** Correlations point from the driver to the exposed event; other relations are drawn
    from the event to what it names or where it is. */
export function GraphCanvas({
  nodes,
  edges,
  root,
  selected,
  matches,
  onSelect,
  onExpand,
}: {
  nodes: GraphNode[];
  edges: ImpactEdge[];
  root: string | null;
  selected: string | null;
  matches: ReadonlySet<string>;
  onSelect: (id: string) => void;
  onExpand: (id: string) => void;
}) {
  const flowNodes = useMemo<FlowNode[]>(
    () =>
      nodes.map((item) => ({
        id: item.node.id,
        type: "impact",
        position: { x: item.x, y: item.y },
        data: { item, matched: matches.has(item.node.id), root: item.node.id === root, onExpand },
        selected: item.node.id === selected,
        ariaLabel: `${kindLabel(item.node.kind, item.node.entity_type)}: ${item.node.label}${
          item.expanded ? ", expanded" : ""
        }`,
      })),
    [nodes, matches, root, selected, onExpand],
  );
  const flowEdges = useMemo<FlowEdge[]>(
    () =>
      edges.map((edge) => ({
        id: edge.id,
        source: edge.source,
        target: edge.target,
        type: "impact",
        data: { edge },
        selected: edge.id === selected,
        markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 14 },
        ariaLabel: `${relationLabel(edge.relation)}, ${classStyle(edge.evidence_class).label}`,
      })),
    [edges, selected],
  );
  const onNodesChange = useCallback<OnNodesChange<FlowNode>>(
    (changes) => {
      for (const change of changes.getByType("select")) if (change.selected) onSelect(change.id);
    },
    [onSelect],
  );
  const onEdgesChange = useCallback<OnEdgesChange<FlowEdge>>(
    (changes) => {
      for (const change of changes.getByType("select")) if (change.selected) onSelect(change.id);
    },
    [onSelect],
  );
  return (
    <div className="h-128 w-full overflow-hidden rounded-md border border-border">
      <ReactFlow<FlowNode, FlowEdge>
        className="impact-flow"
        nodes={flowNodes}
        edges={flowEdges}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onNodeClick={(_, node) => {
          onSelect(node.id);
        }}
        onEdgeClick={(_, edge) => {
          onSelect(edge.id);
        }}
        nodesDraggable={false}
        nodesConnectable={false}
        zoomOnDoubleClick={false}
        // Raising the selected node would raise its lines too, over the other nodes.
        elevateNodesOnSelect={false}
        onlyRenderVisibleElements
        fitView
        fitViewOptions={{ padding: 0.25 }}
        minZoom={0.15}
        aria-label="Impact graph"
      >
        <Background gap={24} />
        <Controls showInteractive={false} aria-label="Zoom controls" />
        <MiniMap
          pannable
          zoomable
          position="top-right"
          style={{ width: 150, height: 100 }}
          ariaLabel="Overview of the whole graph"
        />
      </ReactFlow>
    </div>
  );
}
