/* Display names for verification values. Pure; colours are semantic tones only. */

type Tone = "neutral" | "accent" | "success" | "warning" | "danger" | "info" | "outline";

interface Shown {
  label: string;
  tone: Tone;
  help: string;
}

const UNKNOWN: Shown = { label: "Unknown", tone: "outline", help: "Not assessed yet." };

export const CLAIM_STATUS: Record<string, Shown> = {
  supported: {
    label: "Supported",
    tone: "success",
    help: "Two independent origins, or the primary source that measured it, and no contradiction. Not the same as verified.",
  },
  disputed: {
    label: "Disputed",
    tone: "danger",
    help: "Independent reports disagree.",
  },
  unverified: {
    label: "Unverified",
    tone: "warning",
    help: "Not independently corroborated: one origin, however many copies.",
  },
  refuted: { label: "Refuted", tone: "danger", help: "Set by a person reviewing the evidence." },
};

export const CLAIM_BASIS: Record<string, Shown> = {
  source_reported: {
    label: "Reported by sources",
    tone: "neutral",
    help: "A value the sources state, read from their text.",
  },
  rule_derived: {
    label: "WorldNexus summary",
    tone: "outline",
    help: "A sentence WorldNexus built from stored fields.",
  },
  ai_inference: {
    label: "AI inference",
    tone: "accent",
    help: "Written by a language model from the cited records.",
  },
};

export const EVIDENCE_LABEL: Record<string, Shown> = {
  primary_source: {
    label: "Primary source",
    tone: "info",
    help: "Publishes its own observations or measurements.",
  },
  official_statement: {
    label: "Official statement",
    tone: "info",
    help: "A government or institutional body speaking, directly or as quoted.",
  },
  secondary_reporting: {
    label: "Secondary reporting",
    tone: "neutral",
    help: "A news outlet or aggregator reporting what others observed or said.",
  },
  unverified_report: {
    label: "Unverified report",
    tone: "warning",
    help: "Speculative wording or a source nobody has reviewed. Not counted as support.",
  },
};

export const STANCE: Record<string, string> = {
  supports: "Supporting",
  refutes: "Contradicting",
  context: "Context",
};

export const QUALITY_FLAGS: Record<string, string> = {
  no_publication_date: "No publication date",
  retrieved_late: "Retrieved over a week after publication",
  no_link: "No link to the original",
  unverified: "Unverified",
  anonymous_attribution: "Anonymous attribution",
  copy_of_other_report: "Copy of another report",
  source_type_unreviewed: "Source type not reviewed",
};

export function shown(table: Record<string, Shown>, key: string | null | undefined): Shown {
  return (key ? table[key] : undefined) ?? UNKNOWN;
}
