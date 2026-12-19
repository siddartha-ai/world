import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import {
  useEventCorrelations,
  type CorrelationEdge,
  type CorrelationNode,
  type GraphOptions,
} from "./api";
import { CorrelationGraph, CorrelationLegend } from "./correlation-graph";
import { categoryName, labelStyle, relationName } from "./labels";

type View = "graph" | "list";

/**
 * An event's cross-category correlations (ADR-0028) as a knowledge graph and as a list.
 * Labels say how well each one is supported; only "directly documented" reports a cause,
 * and then as the quoted source's statement. Source text is rendered as text only.
 */
export function CorrelationsPanel({ eventId }: { eventId: string }) {
  const [centerId, setCenterId] = useState(eventId);
  const [selectedId, setSelectedId] = useState<string | undefined>(undefined);
  const [view, setView] = useState<View>("graph");
  const [options, setOptions] = useState<GraphOptions>({ depth: 1, includeStale: false });
  const query = useEventCorrelations(centerId, options);

  if (query.isPending) {
    return (
      <div className="flex flex-col gap-2" aria-busy="true">
        <Skeleton className="h-5 w-48" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }
  if (query.isError) {
    const error = query.error instanceof ApiError ? query.error : undefined;
    return (
      <ErrorState
        density="compact"
        title={error?.status === 404 ? "Event not found" : "Correlations could not be loaded"}
        description={error?.message}
        reference={error?.requestId}
        action={
          <Button size="sm" onClick={() => void query.refetch()}>
            Retry
          </Button>
        }
      />
    );
  }

  const graph = query.data;
  const nodes = new Map(graph.nodes.map((n) => [n.event_id, n]));
  const center = nodes.get(centerId);
  const selected = selectedId ? nodes.get(selectedId) : undefined;
  const selectedEdges = selected
    ? graph.edges.filter(
        (e) => e.from_event_id === selected.event_id || e.to_event_id === selected.event_id,
      )
    : [];

  return (
    <div className="flex flex-col gap-3">
      <p className="type-small text-foreground-muted">
        Relationships between{" "}
        {center ? <strong className="text-foreground">{center.title}</strong> : "this event"} and
        events of other kinds. An arrow runs from the driver to the exposed event. Timing alone
        never makes a correlation, and none of these states a cause unless a source does.
        {graph.evaluated_at ? ` Last evaluated ${formatDateTime(graph.evaluated_at)}.` : null}
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <div role="group" aria-label="View" className="flex gap-1">
          <Button
            size="xs"
            variant={view === "graph" ? "secondary" : "ghost"}
            aria-pressed={view === "graph"}
            onClick={() => {
              setView("graph");
            }}
          >
            Graph
          </Button>
          <Button
            size="xs"
            variant={view === "list" ? "secondary" : "ghost"}
            aria-pressed={view === "list"}
            onClick={() => {
              setView("list");
            }}
          >
            List
          </Button>
        </div>
        <Button
          size="xs"
          variant="ghost"
          aria-pressed={options.depth === 2}
          onClick={() => {
            setOptions((o) => ({ ...o, depth: o.depth === 2 ? 1 : 2 }));
          }}
        >
          {options.depth === 2 ? "Direct links only" : "Show second-degree links"}
        </Button>
        <Button
          size="xs"
          variant="ghost"
          aria-pressed={options.includeStale}
          onClick={() => {
            setOptions((o) => ({ ...o, includeStale: !o.includeStale }));
          }}
        >
          {options.includeStale ? "Hide expired" : "Include expired"}
        </Button>
        {centerId !== eventId ? (
          <Button
            size="xs"
            variant="ghost"
            onClick={() => {
              setCenterId(eventId);
              setSelectedId(undefined);
            }}
          >
            Back to the event you opened
          </Button>
        ) : null}
      </div>

      {graph.edges.length === 0 ? (
        <EmptyState
          density="compact"
          kind="empty"
          title="No correlations found"
          description="No event of another kind meets the correlation rules for this one. Same-incident reports and shared actors appear with the event's sources instead."
        />
      ) : view === "graph" ? (
        <div className="flex flex-col gap-3">
          <CorrelationGraph
            nodes={graph.nodes}
            edges={graph.edges}
            centerId={centerId}
            selectedId={selectedId}
            onSelect={(id) => {
              setSelectedId((current) => (current === id ? undefined : id));
            }}
          />
          <CorrelationLegend />
          {selected ? (
            <section
              aria-label="Selected event"
              className="flex flex-col gap-2 rounded-md border border-border bg-surface-1 p-3"
            >
              <NodeSummary node={selected} />
              {selected.event_id !== centerId ? (
                <div>
                  <Button
                    size="xs"
                    variant="secondary"
                    onClick={() => {
                      setCenterId(selected.event_id);
                      setSelectedId(undefined);
                    }}
                  >
                    Center the graph on this event
                  </Button>
                </div>
              ) : null}
              <ul className="flex flex-col gap-2" aria-label="Correlations of the selected event">
                {selectedEdges.map((edge) => (
                  <CorrelationItem key={edge.id} edge={edge} nodes={nodes} />
                ))}
              </ul>
            </section>
          ) : (
            <p className="type-small text-foreground-subtle">
              Select an event to see why it is linked.
            </p>
          )}
        </div>
      ) : (
        <ul className="flex flex-col gap-2" aria-label="Correlations">
          {graph.edges.map((edge) => (
            <CorrelationItem key={edge.id} edge={edge} nodes={nodes} />
          ))}
        </ul>
      )}
      {graph.truncated ? (
        <p className="type-small text-foreground-subtle">
          Showing the first {graph.nodes.length} events; more are linked.
        </p>
      ) : null}
    </div>
  );
}

function NodeSummary({ node }: { node: CorrelationNode }) {
  return (
    <div className="flex flex-col gap-0.5">
      <p className="text-sm font-medium text-foreground">{node.title}</p>
      <p className="type-small text-foreground-subtle">
        {categoryName(node.category)}
        {node.subcategory ? ` · ${categoryName(node.subcategory)}` : ""} ·{" "}
        {formatDateTime(node.occurred_at)}
        {node.place_name ? ` · ${node.place_name}` : ""}
        {node.status === "retracted" ? " · retracted" : ""}
      </p>
    </div>
  );
}

function facts(edge: CorrelationEdge): string[] {
  const e = edge.evidence;
  const out: string[] = [];
  if (e.lag_hours !== null) {
    const hours = Math.abs(e.lag_hours);
    const span =
      hours < 48 ? `${String(Math.round(hours))} h` : `${String(Math.round(hours / 24))} days`;
    out.push(
      e.lag_hours >= 0 ? `${span} after the driver` : `${span} before the driver's recorded time`,
    );
  }
  if (e.proximity === "point" && e.distance_km !== null)
    out.push(`${String(Math.round(e.distance_km))} km apart`);
  if (e.proximity === "country") out.push(`same country (${e.shared_countries.join(", ")})`);
  if (e.shared_entities.length) out.push(`both name ${e.shared_entities.join(", ")}`);
  if (e.shared_locations.length) out.push(`both mention ${e.shared_locations.join(", ")}`);
  if (e.shared_terms.length) out.push(`both concern ${e.shared_terms.join(", ")}`);
  if (e.shared_industries.length) out.push(`shared industry: ${e.shared_industries.join(", ")}`);
  return out;
}

function CorrelationItem({
  edge,
  nodes,
}: {
  edge: CorrelationEdge;
  nodes: Map<string, CorrelationNode>;
}) {
  const style = labelStyle(edge.label);
  const driver = nodes.get(edge.from_event_id);
  const exposed = nodes.get(edge.to_event_id);
  return (
    <li className="flex flex-col gap-1.5 rounded-md border border-border bg-surface-1 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={style.tone} title={style.help}>
          {style.label}
        </Badge>
        <span className="type-small text-foreground-subtle">
          Confidence {Math.round(edge.confidence * 100)}%
        </span>
        {!edge.is_active ? (
          <Badge tone="outline" size="sm" title={edge.inactive_reason ?? undefined}>
            No longer supported
          </Badge>
        ) : edge.expired ? (
          <Badge tone="outline" size="sm">
            Expired, awaiting re-evaluation
          </Badge>
        ) : null}
      </div>
      <p className="text-sm text-foreground">
        <span className="font-medium">{relationName(edge.relation_type)}</span>
        {": "}
        {driver?.title ?? "an event"} <span aria-label="to">→</span> {exposed?.title ?? "an event"}
      </p>
      <p className="type-small text-foreground-muted">{edge.explanation}</p>
      {edge.evidence.attribution_excerpt ? (
        <blockquote className="border-l-2 border-border pl-2 type-small text-foreground">
          {edge.evidence.attribution_excerpt}
        </blockquote>
      ) : null}
      {facts(edge).length > 0 ? (
        <ul className="flex flex-wrap gap-1" aria-label="Evidence">
          {facts(edge).map((fact) => (
            <li key={fact}>
              <Badge tone="outline" size="sm">
                {fact}
              </Badge>
            </li>
          ))}
        </ul>
      ) : null}
      <p className="type-small text-foreground-subtle">
        From {edge.supporting_record_ids.length} source{" "}
        {edge.supporting_record_ids.length === 1 ? "record" : "records"} · rules {edge.rule_version}{" "}
        · evaluated {formatDateTime(edge.evaluated_at)} · re-evaluated by{" "}
        {formatDateTime(edge.expires_at)}
        {!edge.is_active && edge.inactive_reason ? ` · ${edge.inactive_reason}` : ""}
      </p>
    </li>
  );
}
