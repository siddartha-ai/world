/* Display names and styles for the impact graph. Pure. Every evidence class has its own
   line pattern, so the graph never depends on colour alone. */

type Tone = "neutral" | "accent" | "success" | "warning" | "danger" | "info" | "outline";

export interface ClassStyle {
  label: string;
  tone: Tone;
  help: string;
  /** Stroke utility for the legend. */
  strokeClass: string;
  /** The same token as a CSS value, for graph edges (React Flow's own styles outrank
      utility classes there). */
  strokeVar: string;
  dash: string | undefined;
}

export const EVIDENCE_CLASSES: Record<string, ClassStyle> = {
  direct: {
    label: "Direct evidence",
    tone: "success",
    help: "A source states it: the report names it, the event is recorded there, or a source attributes the link (quoted).",
    strokeClass: "stroke-success",
    strokeVar: "var(--success)",
    dash: undefined,
  },
  inferred: {
    label: "Inferred",
    tone: "info",
    help: "Rules derived it from shared time, place, names or categories. Not a statement that one caused the other.",
    strokeClass: "stroke-info",
    strokeVar: "var(--info)",
    dash: "8 4",
  },
  hypothetical: {
    label: "Hypothetical",
    tone: "outline",
    help: "A weak signal, such as sharing a country or an industry. Something to check, not a finding.",
    strokeClass: "stroke-foreground-subtle",
    strokeVar: "var(--foreground-subtle)",
    dash: "2 5",
  },
};

export const CLASS_ORDER = ["direct", "inferred", "hypothetical"] as const;

export function classStyle(value: string): ClassStyle {
  return (
    EVIDENCE_CLASSES[value] ?? {
      label: value,
      tone: "outline",
      help: "Not a class this version knows.",
      strokeClass: "stroke-foreground-subtle",
      strokeVar: "var(--foreground-subtle)",
      dash: "2 5",
    }
  );
}

/** Relation -> filter group and display name. */
export const RELATIONS: Record<string, { group: string; label: string }> = {
  located_in: { group: "location", label: "Located in" },
  mentions: { group: "mentions", label: "Named in a report" },
  infrastructure_disruption: { group: "correlation", label: "Infrastructure disruption" },
  commodity_exposure: { group: "correlation", label: "Commodity exposure" },
  software_ecosystem_exposure: { group: "correlation", label: "Software ecosystem exposure" },
  industry_exposure: { group: "correlation", label: "Industry exposure" },
  same_incident: { group: "link", label: "Same incident" },
  possibly_same_incident: { group: "link", label: "Possibly the same incident" },
  shared_actor: { group: "link", label: "Shared organization or person" },
  co_located: { group: "link", label: "Close in place and time" },
};

export const RELATION_GROUPS: { id: string; label: string }[] = [
  { id: "correlation", label: "Cross-category correlations" },
  { id: "link", label: "Related reports" },
  { id: "mentions", label: "Organizations, places, industries" },
  { id: "location", label: "Countries" },
];

export function relationLabel(relation: string): string {
  return RELATIONS[relation]?.label ?? relation.replaceAll("_", " ");
}

export function relationGroup(relation: string): string {
  return RELATIONS[relation]?.group ?? "link";
}

export const CORRELATION_LABELS: Record<string, string> = {
  directly_documented: "Directly documented",
  strongly_supported: "Strongly supported association",
  potential_association: "Potential association",
  hypothesis: "Hypothesis",
};

export const KIND_LABELS: Record<string, string> = {
  event: "Event",
  country: "Country",
  industry: "Industry",
  entity: "Organization or place",
};

export const ENTITY_LABELS: Record<string, string> = {
  organization: "Organization",
  company: "Company",
  location: "Place",
};

export function kindLabel(kind: string, entityType?: string | null): string {
  if (kind === "entity" && entityType) return ENTITY_LABELS[entityType] ?? entityType;
  return KIND_LABELS[kind] ?? kind;
}

export function confidenceText(value: number | null): string {
  return value === null ? "No score" : `${String(Math.round(value * 100))}%`;
}

export const WINDOWS = [30, 90, 365] as const;
export const DEFAULT_WINDOW = 90;

export function parseWindow(value: string | null): number {
  const days = Number(value);
  return WINDOWS.find((w) => w === days) ?? DEFAULT_WINDOW;
}
