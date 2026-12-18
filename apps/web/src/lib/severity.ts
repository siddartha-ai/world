/**
 * The event severity scale, after OASIS CAP 1.2, as defined by the canonical
 * event format (docs/architecture/canonical-events.md §4). This is UI
 * vocabulary: once the generated API client exists, its severity level type
 * must stay assignable to SeverityLevel.
 */
export const SEVERITY_LEVELS = ["unknown", "minor", "moderate", "severe", "extreme"] as const;

export type SeverityLevel = (typeof SEVERITY_LEVELS)[number];

export const SEVERITY_LABELS: Record<SeverityLevel, string> = {
  unknown: "Unknown",
  minor: "Minor",
  moderate: "Moderate",
  severe: "Severe",
  extreme: "Extreme",
};

/** 0 for unknown, 1 (minor) to 4 (extreme). Use for sorting and meters. */
export const SEVERITY_RANK: Record<SeverityLevel, number> = {
  unknown: 0,
  minor: 1,
  moderate: 2,
  severe: 3,
  extreme: 4,
};

export function isSeverityLevel(value: unknown): value is SeverityLevel {
  return typeof value === "string" && (SEVERITY_LEVELS as readonly string[]).includes(value);
}
