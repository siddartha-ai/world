import type { RiskActivity } from "./api";

/* Display helpers for risk indicators. Pure. */

export const ACTIVITY_LABELS: Record<RiskActivity["state"], string> = {
  above_usual: "Above usual range",
  within_usual: "Within usual range",
  below_usual: "Below usual range",
  insufficient_history: "Not enough history",
  incomplete_coverage: "Incomplete coverage",
};

export const ACTIVITY_TONES: Record<
  RiskActivity["state"],
  "warning" | "neutral" | "info" | "outline"
> = {
  above_usual: "warning",
  within_usual: "neutral",
  below_usual: "info",
  insufficient_history: "outline",
  incomplete_coverage: "outline",
};

export function categoryLabel(slug: string): string {
  const words = slug.replaceAll("-", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function percent(value: number | null | undefined, digits = 0): string {
  return value === null || value === undefined ? "–" : `${(value * 100).toFixed(digits)}%`;
}

/** One sentence explaining an activity result, with its numbers. */
export function explainActivity(activity: RiskActivity, days: number): string {
  const n = `${String(activity.observed)} ${activity.observed === 1 ? "event" : "events"}`;
  const period = `the last ${String(days)} days`;
  switch (activity.state) {
    case "above_usual":
    case "within_usual":
    case "below_usual": {
      const usual = activity.usual;
      if (!usual) return `${n} in ${period}.`;
      return `${n} in ${period}; the usual range from the previous ${String(usual.windows_used)} periods is ${String(usual.lower)}–${String(usual.upper)} (expected ${usual.expected.toFixed(1)}).`;
    }
    case "insufficient_history":
      return `${n} in ${period}. Only ${String(activity.baseline.length)} earlier periods have enough source coverage; at least 4 are needed for a usual range.`;
    case "incomplete_coverage":
      return `${n} in ${period}, but the sources were polled for only ${percent(activity.coverage)} of it, so it is not compared.`;
  }
}
