import { ExternalLink } from "lucide-react";
import { Link } from "react-router";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SeverityBadge } from "@/components/severity";
import { CorrelationsDrawer } from "@/features/correlations";
import { EvidenceDrawer } from "@/features/evidence";
import { formatDateTime } from "@/lib/format";
import { isSeverityLevel } from "@/lib/severity";
import { safeExternalUrl } from "@/lib/url";
import type { ImpactEdge } from "./api";
import type { GraphNode } from "./graph-state";
import { CORRELATION_LABELS, classStyle, confidenceText, kindLabel, relationLabel } from "./labels";

/** What one edge rests on: its class, confidence, explanation, quote and sources. */
export function EdgeDetails({
  edge,
  nameOf,
  onSelect,
}: {
  edge: ImpactEdge;
  nameOf: (id: string) => string;
  onSelect: (id: string) => void;
}) {
  const style = classStyle(edge.evidence_class);
  return (
    <section aria-label="Selected relationship" className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={style.tone} title={style.help}>
          {style.label}
        </Badge>
        {edge.label ? (
          <Badge tone="outline" size="sm">
            {CORRELATION_LABELS[edge.label] ?? edge.label}
          </Badge>
        ) : null}
        <span className="type-small text-foreground-muted">
          Confidence {confidenceText(edge.confidence)}
        </span>
      </div>
      <p className="text-sm text-foreground">
        <button
          type="button"
          className="text-accent hover:underline focus-visible:focus-ring"
          onClick={() => {
            onSelect(edge.source);
          }}
        >
          {nameOf(edge.source)}
        </button>{" "}
        <span className="text-foreground-muted">→ {relationLabel(edge.relation)} →</span>{" "}
        <button
          type="button"
          className="text-accent hover:underline focus-visible:focus-ring"
          onClick={() => {
            onSelect(edge.target);
          }}
        >
          {nameOf(edge.target)}
        </button>
      </p>
      <p className="type-small text-foreground-muted">{style.help}</p>
      <p className="text-sm text-foreground">{edge.explanation}</p>
      {edge.quote ? (
        <blockquote className="border-l-2 border-border pl-2 type-small text-foreground">
          {edge.quote}
        </blockquote>
      ) : null}
      {edge.evaluated_at ? (
        <p className="type-small text-foreground-subtle">
          Evaluated {formatDateTime(edge.evaluated_at)}
        </p>
      ) : null}
      <Sources edge={edge} />
    </section>
  );
}

function Sources({ edge }: { edge: ImpactEdge }) {
  if (edge.sources.length === 0) {
    return (
      <p className="type-small text-foreground-subtle">
        Derived by rules from the two events; open either event's evidence for its sources.
      </p>
    );
  }
  return (
    <ul className="flex flex-col gap-1" aria-label="Sources">
      {edge.sources.map((source, i) => {
        const url = safeExternalUrl(source.source_url);
        return (
          <li key={i} className="type-small text-foreground-muted">
            <span className="text-foreground">{source.source_name}</span>
            {url ? (
              <>
                {" "}
                <a
                  href={url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-accent hover:underline focus-visible:focus-ring"
                >
                  Open
                  <ExternalLink aria-hidden="true" className="size-3" />
                  <span className="sr-only">(opens in a new tab)</span>
                </a>
              </>
            ) : null}
            {` · Retrieved ${formatDateTime(source.fetched_at)}`}
            {source.attribution ? ` · ${source.attribution}` : ""}
          </li>
        );
      })}
    </ul>
  );
}

/** One node: what it is, its relationships, and how to grow or open it. */
export function NodeDetails({
  item,
  edges,
  nameOf,
  busy,
  onToggle,
  onMore,
  onSelect,
}: {
  item: GraphNode;
  edges: ImpactEdge[];
  nameOf: (id: string) => string;
  busy: boolean;
  onToggle: () => void;
  onMore: () => void;
  onSelect: (id: string) => void;
}) {
  const { node } = item;
  const event = node.event;
  const loaded = edges.length;
  return (
    <section aria-label="Selected node" className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="neutral">{kindLabel(node.kind, node.entity_type)}</Badge>
        {event && isSeverityLevel(event.severity_level) ? (
          <SeverityBadge level={event.severity_level} />
        ) : null}
      </div>
      <h3 className="text-sm font-semibold text-foreground">{node.label}</h3>
      {event ? (
        <p className="type-small text-foreground-muted">
          {event.category.replaceAll("-", " ")} · occurred {formatDateTime(event.occurred_at)}
          {event.place_name ? ` · ${event.place_name}` : ""} · last seen{" "}
          {formatDateTime(event.last_seen_at)}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <Button size="sm" onClick={onToggle} disabled={busy}>
          {item.expanded ? "Collapse" : busy ? "Loading…" : "Expand"}
        </Button>
        {item.expanded && item.nextCursor ? (
          <Button size="sm" variant="secondary" onClick={onMore} disabled={busy}>
            Load more{item.total !== null ? ` (${String(item.total)} in all)` : ""}
          </Button>
        ) : null}
        {event ? (
          <>
            <EvidenceDrawer eventId={event.event_id} />
            <CorrelationsDrawer eventId={event.event_id} />
            <Button size="sm" variant="ghost" asChild>
              <Link to={`/ai-intelligence?events=${event.event_id}`}>Ask the analyst</Link>
            </Button>
          </>
        ) : null}
        {node.kind === "country" && node.country_code ? (
          <Button size="sm" variant="ghost" asChild>
            <Link to={`/countries/${node.country_code}`}>Country profile</Link>
          </Button>
        ) : null}
      </div>
      {item.expanded && item.total !== null ? (
        <p className="type-small text-foreground-subtle">
          {item.total === 0
            ? "Nothing stored connects to this node."
            : `${String(item.total)} connected in the period.`}
        </p>
      ) : null}
      {loaded > 0 ? (
        <div>
          <h4 className="type-small font-medium text-foreground-muted">
            Relationships shown ({loaded})
          </h4>
          <ul className="mt-1 flex flex-col gap-1">
            {edges.map((edge) => {
              const other = edge.source === node.id ? edge.target : edge.source;
              return (
                <li key={edge.id}>
                  <button
                    type="button"
                    className="type-small text-left text-accent hover:underline focus-visible:focus-ring"
                    onClick={() => {
                      onSelect(edge.id);
                    }}
                  >
                    {relationLabel(edge.relation)}: {nameOf(other)} (
                    {classStyle(edge.evidence_class).label.toLowerCase()})
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
