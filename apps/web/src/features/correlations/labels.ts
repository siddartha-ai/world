/* Display names for correlation values. Pure; colours are semantic tones only, and every
   label also has its own line pattern so it never depends on colour alone. */

type Tone = "neutral" | "accent" | "success" | "warning" | "danger" | "info" | "outline";

export interface LabelStyle {
  label: string;
  tone: Tone;
  help: string;
  /** Text-colour utility the SVG line inherits through currentColor. */
  colorClass: string;
  dash: string | undefined;
  width: number;
}

export const CORRELATION_LABELS: Record<string, LabelStyle> = {
  directly_documented: {
    label: "Directly documented",
    tone: "success",
    help: "A source attributes the link in so many words; the sentence is quoted.",
    colorClass: "text-success",
    dash: undefined,
    width: 2.5,
  },
  strongly_supported: {
    label: "Strongly supported association",
    tone: "info",
    help: "Time, place and category fit, and a shared detail (company, place, commodity) corroborates it. Not a cause.",
    colorClass: "text-info",
    dash: "8 3",
    width: 2,
  },
  potential_association: {
    label: "Potential association",
    tone: "warning",
    help: "Only time, place and category fit. Not a cause.",
    colorClass: "text-warning",
    dash: "4 4",
    width: 1.5,
  },
  hypothesis: {
    label: "Hypothesis",
    tone: "outline",
    help: "A weak signal, such as sharing a country or an industry. Something to check.",
    colorClass: "text-foreground-subtle",
    dash: "1 4",
    width: 1.5,
  },
};

const UNKNOWN: LabelStyle = {
  label: "Unknown",
  tone: "outline",
  help: "Not a label this version knows.",
  colorClass: "text-foreground-subtle",
  dash: "1 4",
  width: 1,
};

export function labelStyle(label: string): LabelStyle {
  return CORRELATION_LABELS[label] ?? UNKNOWN;
}

export const RELATION_TYPES: Record<string, string> = {
  infrastructure_disruption: "Infrastructure disruption near a natural hazard",
  commodity_exposure: "Commodity exposure to a supply disruption",
  software_ecosystem_exposure: "Software ecosystem exposure to a cyber threat",
  industry_exposure: "Industry exposure to a trade restriction",
};

export function relationName(type: string): string {
  return RELATION_TYPES[type] ?? type.replaceAll("_", " ");
}

export function categoryName(slug: string): string {
  const words = slug.replaceAll("-", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}
