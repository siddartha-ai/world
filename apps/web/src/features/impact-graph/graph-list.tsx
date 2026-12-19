import { Badge } from "@/components/ui/badge";
import type { ImpactEdge } from "./api";
import { classStyle, confidenceText, relationLabel } from "./labels";

/** Every visible relationship as a table: the non-graphical view of the same graph. */
export function GraphList({
  edges,
  nameOf,
  selected,
  onSelect,
}: {
  edges: ImpactEdge[];
  nameOf: (id: string) => string;
  selected: string | null;
  onSelect: (id: string) => void;
}) {
  const cell = "border-b border-border-subtle px-2 py-1.5 text-left align-top";
  return (
    <div className="max-h-128 overflow-auto rounded-md border border-border">
      <table className="w-full border-collapse text-sm">
        <caption className="sr-only">Relationships in the graph</caption>
        <thead>
          <tr className="text-foreground-muted">
            <th scope="col" className={cell}>
              From
            </th>
            <th scope="col" className={cell}>
              Relationship
            </th>
            <th scope="col" className={cell}>
              To
            </th>
            <th scope="col" className={cell}>
              Evidence
            </th>
            <th scope="col" className={cell}>
              Confidence
            </th>
          </tr>
        </thead>
        <tbody>
          {edges.map((edge) => {
            const style = classStyle(edge.evidence_class);
            return (
              <tr key={edge.id} className={edge.id === selected ? "bg-accent-subtle" : undefined}>
                <td className={cell}>
                  <button
                    type="button"
                    className="text-left text-accent hover:underline focus-visible:focus-ring"
                    onClick={() => {
                      onSelect(edge.source);
                    }}
                  >
                    {nameOf(edge.source)}
                  </button>
                </td>
                <td className={cell}>
                  <button
                    type="button"
                    className="text-left text-foreground hover:underline focus-visible:focus-ring"
                    onClick={() => {
                      onSelect(edge.id);
                    }}
                  >
                    {relationLabel(edge.relation)}
                  </button>
                </td>
                <td className={cell}>
                  <button
                    type="button"
                    className="text-left text-accent hover:underline focus-visible:focus-ring"
                    onClick={() => {
                      onSelect(edge.target);
                    }}
                  >
                    {nameOf(edge.target)}
                  </button>
                </td>
                <td className={cell}>
                  <Badge tone={style.tone} size="sm" title={style.help}>
                    {style.label}
                  </Badge>
                </td>
                <td className={`${cell} text-foreground-muted`}>
                  {confidenceText(edge.confidence)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
