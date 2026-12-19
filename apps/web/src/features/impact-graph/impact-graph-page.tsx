import { Share2 } from "lucide-react";
import { useCallback, useId, useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardHeading,
  CardTitle,
} from "@/components/ui/card";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { PageContainer, PageHeader, useCountries } from "@/features/shell";
import { ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useExpandNode, useImpactNode, useImpactSeeds } from "./api";
import { EdgeDetails, NodeDetails } from "./details";
import { GraphCanvas } from "./graph-canvas";
import { GraphList } from "./graph-list";
import {
  EMPTY,
  MAX_NODES,
  addExpansion,
  collapse,
  search,
  visible,
  type GraphState,
} from "./graph-state";
import {
  CLASS_ORDER,
  RELATION_GROUPS,
  WINDOWS,
  classStyle,
  parseWindow,
  relationGroup,
} from "./labels";

const ALL_CLASSES = new Set<string>(CLASS_ORDER);
const ALL_GROUPS = new Set(RELATION_GROUPS.map((g) => g.id));

function toggled(set: ReadonlySet<string>, value: string): Set<string> {
  const next = new Set(set);
  if (next.has(value)) next.delete(value);
  else next.add(value);
  return next;
}

function errorText(error: unknown): string {
  if (error instanceof ApiError && error.status === 404) return "That node does not exist.";
  if (error instanceof ApiError && error.status === 422) return "That is not a valid node.";
  return "The graph could not be loaded.";
}

/** The Global Impact Graph: start from an event or country and expand outwards. */
export function ImpactGraphPage() {
  const [params, setParams] = useSearchParams();
  const start = params.get("node");
  const days = parseWindow(params.get("days"));

  const setParam = (key: string, value: string | null) => {
    setParams((p) => {
      const next = new URLSearchParams(p);
      if (value === null) next.delete(key);
      else next.set(key, value);
      return next;
    });
  };

  return (
    <PageContainer>
      <PageHeader
        title="Impact Graph"
        icon={<Share2 aria-hidden="true" />}
        description="How a reported event may relate to countries, organizations, places, industries and other events. Every line says whether a source states it, rules inferred it, or it is only a hypothesis; none is a claim that one event caused another unless a quoted source says so."
        actions={
          <div role="group" aria-label="Period" className="flex gap-1">
            {WINDOWS.map((w) => (
              <Button
                key={w}
                size="xs"
                variant={w === days ? "secondary" : "ghost"}
                aria-pressed={w === days}
                onClick={() => {
                  setParam("days", String(w));
                }}
              >
                {w === 365 ? "1Y" : `${String(w)}D`}
              </Button>
            ))}
          </div>
        }
      />
      {start ? (
        <Explorer
          key={`${start}|${String(days)}`}
          start={start}
          days={days}
          onRestart={() => {
            setParam("node", null);
          }}
        />
      ) : (
        <StartPicker
          days={days}
          onPick={(id) => {
            setParam("node", id);
          }}
        />
      )}
    </PageContainer>
  );
}

function StartPicker({ days, onPick }: { days: number; onPick: (id: string) => void }) {
  const seeds = useImpactSeeds(days);
  const countries = useCountries();
  const countryId = useId();
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardHeading>
            <CardTitle>Start from an event</CardTitle>
            <CardDescription>
              Recent events with the most cross-category correlations.
            </CardDescription>
          </CardHeading>
        </CardHeader>
        <CardContent>
          {seeds.isPending ? (
            <Skeleton className="h-32 w-full" />
          ) : seeds.isError ? (
            <ErrorState density="compact" title="Starting points could not be loaded" />
          ) : seeds.data.length === 0 ? (
            <EmptyState
              density="compact"
              kind="empty"
              title="No correlated events yet"
              description="Correlations appear once the intelligence pipeline has processed events from more than one category. You can still start from a country."
            />
          ) : (
            <ul className="flex flex-col gap-1" aria-label="Starting events">
              {seeds.data.map((seed) => (
                <li key={seed.node.id}>
                  <button
                    type="button"
                    className="flex w-full items-center justify-between gap-2 rounded-sm px-1 py-1 text-left text-sm text-foreground hover:bg-surface-2 focus-visible:focus-ring"
                    onClick={() => {
                      onPick(seed.node.id);
                    }}
                  >
                    <span>
                      {seed.node.label}
                      {seed.node.event ? (
                        <span className="block type-small text-foreground-subtle">
                          {formatDateTime(seed.node.event.occurred_at)}
                        </span>
                      ) : null}
                    </span>
                    <Badge tone="neutral" size="sm">
                      {seed.correlations} {seed.correlations === 1 ? "link" : "links"}
                    </Badge>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardHeading>
            <CardTitle>Start from a country</CardTitle>
            <CardDescription>Its recent events, a page at a time.</CardDescription>
          </CardHeading>
        </CardHeader>
        <CardContent>
          <label htmlFor={countryId} className="sr-only">
            Country
          </label>
          <select
            id={countryId}
            value=""
            onChange={(e) => {
              if (e.target.value) onPick(`country:${e.target.value}`);
            }}
            className="h-8 w-full rounded-md border border-border bg-surface-1 px-2 text-sm text-foreground focus-visible:focus-ring"
          >
            <option value="">Choose a country…</option>
            {(countries.data ?? []).map((c) => (
              <option key={c.code} value={c.code}>
                {c.name}
              </option>
            ))}
          </select>
        </CardContent>
      </Card>
    </div>
  );
}

function Explorer({
  start,
  days,
  onRestart,
}: {
  start: string;
  days: number;
  onRestart: () => void;
}) {
  const expand = useExpandNode(days);
  const root = useImpactNode(start, days);
  // Expansions the user added on top of the start node's own neighbourhood.
  const [grown, setGrown] = useState<GraphState | null>(null);
  const [selected, setSelected] = useState<string | null>(start);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [classes, setClasses] = useState<ReadonlySet<string>>(ALL_CLASSES);
  const [groups, setGroups] = useState<ReadonlySet<string>>(ALL_GROUPS);
  const [query, setQuery] = useState("");
  const [view, setView] = useState<"graph" | "list">("graph");
  const searchId = useId();

  const base = useMemo(() => (root.data ? addExpansion(EMPTY, root.data) : EMPTY), [root.data]);
  const graph = grown ?? base;

  const grow = useCallback(
    async (id: string, cursor: string | null = null) => {
      setBusy(id);
      setError(null);
      try {
        const expansion = await expand(id, cursor);
        setGrown((g) => addExpansion(g ?? base, expansion));
      } catch (e) {
        setError(e);
      } finally {
        setBusy(null);
      }
    },
    [expand, base],
  );

  const shown = useMemo(
    () => visible(graph, { classes, groups }, relationGroup),
    [graph, classes, groups],
  );
  const matches = useMemo(() => search(graph, query), [graph, query]);
  const matchIds = useMemo(() => new Set(matches.map((m) => m.node.id)), [matches]);
  const nameOf = useCallback((id: string) => graph.nodes[id]?.node.label ?? id, [graph]);

  const toggle = useCallback(
    (id: string) => {
      const item = graph.nodes[id];
      if (!item) return;
      if (item.expanded) setGrown((g) => collapse(g ?? base, id));
      else void grow(id);
    },
    [graph, base, grow],
  );

  const selectedNode = selected ? graph.nodes[selected] : undefined;
  const selectedEdge = selected ? graph.edges[selected] : undefined;
  const full = Object.keys(graph.nodes).length >= MAX_NODES;

  if (graph.root === null) {
    if (root.isError) {
      return (
        <ErrorState
          title={errorText(root.error)}
          action={
            <Button size="sm" onClick={onRestart}>
              Choose another start
            </Button>
          }
        />
      );
    }
    return <Skeleton className="h-128 w-full" aria-busy="true" />;
  }

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
      <Card className="xl:col-span-2">
        <CardHeader>
          <CardHeading>
            <CardTitle>Graph</CardTitle>
            <CardDescription>
              {Object.keys(graph.nodes).length} nodes, {Object.keys(graph.edges).length}{" "}
              relationships. Double-click a node, or select it and press Expand, to load its
              neighbours.
            </CardDescription>
          </CardHeading>
          <div className="flex gap-1" role="group" aria-label="View">
            {(["graph", "list"] as const).map((v) => (
              <Button
                key={v}
                size="xs"
                variant={view === v ? "secondary" : "ghost"}
                aria-pressed={view === v}
                onClick={() => {
                  setView(v);
                }}
              >
                {v === "graph" ? "Graph" : "List"}
              </Button>
            ))}
          </div>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor={searchId} className="sr-only">
              Search the graph
            </label>
            <input
              id={searchId}
              type="search"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
              }}
              placeholder="Search nodes in the graph"
              className="h-8 min-w-56 flex-1 rounded-md border border-border bg-surface-1 px-2 text-sm text-foreground placeholder:text-foreground-subtle focus-visible:focus-ring"
            />
            <Button size="sm" variant="ghost" onClick={onRestart}>
              New start
            </Button>
          </div>
          {query.trim() ? (
            matches.length === 0 ? (
              <p className="type-small text-foreground-muted">No node in the graph matches.</p>
            ) : (
              <ul className="flex flex-wrap gap-1" aria-label="Matching nodes">
                {matches.slice(0, 12).map((m) => (
                  <li key={m.node.id}>
                    <Button
                      size="xs"
                      variant="secondary"
                      onClick={() => {
                        setSelected(m.node.id);
                      }}
                    >
                      {m.node.label}
                    </Button>
                  </li>
                ))}
              </ul>
            )
          ) : null}
          <fieldset className="flex flex-wrap items-center gap-x-4 gap-y-1">
            <legend className="sr-only">Evidence</legend>
            {CLASS_ORDER.map((c) => {
              const style = classStyle(c);
              return (
                <label key={c} className="flex items-center gap-1 type-small text-foreground">
                  <input
                    type="checkbox"
                    checked={classes.has(c)}
                    onChange={() => {
                      setClasses((s) => toggled(s, c));
                    }}
                  />
                  <svg width="24" height="6" aria-hidden="true">
                    <line
                      x1="0"
                      y1="3"
                      x2="24"
                      y2="3"
                      strokeWidth="2"
                      strokeDasharray={style.dash}
                      className={style.strokeClass}
                    />
                  </svg>
                  {style.label}
                </label>
              );
            })}
          </fieldset>
          <fieldset className="flex flex-wrap items-center gap-x-4 gap-y-1">
            <legend className="sr-only">Relationship types</legend>
            {RELATION_GROUPS.map((g) => (
              <label
                key={g.id}
                className="flex items-center gap-1 type-small text-foreground-muted"
              >
                <input
                  type="checkbox"
                  checked={groups.has(g.id)}
                  onChange={() => {
                    setGroups((s) => toggled(s, g.id));
                  }}
                />
                {g.label}
              </label>
            ))}
          </fieldset>
          {error ? <ErrorState density="compact" title={errorText(error)} /> : null}
          {full || graph.dropped > 0 ? (
            <p className="type-small text-warning" role="status">
              The graph holds at most {MAX_NODES} nodes
              {graph.dropped > 0 ? `; ${String(graph.dropped)} neighbours were left out` : ""}.
              Collapse a branch to make room.
            </p>
          ) : null}
          {view === "graph" ? (
            <GraphCanvas
              nodes={shown.nodes}
              edges={shown.edges}
              root={graph.root}
              selected={selected}
              matches={matchIds}
              onSelect={setSelected}
              onExpand={toggle}
            />
          ) : (
            <GraphList
              edges={shown.edges}
              nameOf={nameOf}
              selected={selected}
              onSelect={setSelected}
            />
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardHeading>
            <CardTitle>Evidence</CardTitle>
            <CardDescription>Select a node or a relationship.</CardDescription>
          </CardHeading>
        </CardHeader>
        <CardContent>
          {selectedEdge ? (
            <EdgeDetails edge={selectedEdge} nameOf={nameOf} onSelect={setSelected} />
          ) : selectedNode ? (
            <NodeDetails
              item={selectedNode}
              edges={Object.values(graph.edges).filter(
                (e) => e.source === selectedNode.node.id || e.target === selectedNode.node.id,
              )}
              nameOf={nameOf}
              busy={busy === selectedNode.node.id}
              onToggle={() => {
                toggle(selectedNode.node.id);
              }}
              onMore={() => {
                void grow(selectedNode.node.id, selectedNode.nextCursor);
              }}
              onSelect={setSelected}
            />
          ) : (
            <p className="type-small text-foreground-muted">Nothing selected.</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
