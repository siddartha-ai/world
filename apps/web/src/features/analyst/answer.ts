import type { AnalystAnswer, AnswerSentence } from "./api";

/* Pure helpers for showing analyst answers. */

export const MIN_QUESTION_LENGTH = 3;
export const MAX_QUESTION_LENGTH = 500;
export const MAX_EVENTS = 2;

export const EXAMPLE_QUESTIONS = [
  "What major events are affecting India today?",
  "Summarize recent earthquake developments.",
  "What is happening in global energy markets?",
  "Which reports describe the same incident?",
] as const;

type Tone = "neutral" | "accent" | "success" | "warning" | "danger" | "info" | "outline";

export const SENTENCE_KINDS: Record<
  AnswerSentence["kind"],
  { label: string; tone: Tone; help: string }
> = {
  fact: { label: "Fact", tone: "success", help: "Stated by the cited source." },
  inference: {
    label: "Inference",
    tone: "warning",
    help: "Reasoning from the cited passages, not stated by a source.",
  },
  source_quote: { label: "Quote", tone: "neutral", help: "Quoted from the cited source." },
  finding: {
    label: "WorldNexus finding",
    tone: "info",
    help: "A relationship stored by a WorldNexus rule. Not a causal claim.",
  },
  notice: { label: "Notice", tone: "outline", help: "A statement about the answer itself." },
};

export function describeMode(answer: AnalystAnswer): { label: string; tone: Tone } {
  switch (answer.mode) {
    case "model":
      return { label: `Written by ${answer.model ?? "a language model"}`, tone: "accent" };
    case "search":
      return { label: "Matching passages, no model", tone: "neutral" };
    case "no_evidence":
      return { label: "No matching records", tone: "warning" };
  }
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** `?events=<uuid>,<uuid>`: up to two valid event ids; anything else is ignored. */
export function parseEventIds(raw: string | null): string[] {
  if (!raw) return [];
  const ids = raw
    .split(",")
    .map((s) => s.trim().toLowerCase())
    .filter((s) => UUID.test(s));
  return [...new Set(ids)].slice(0, MAX_EVENTS);
}

/** Only http(s) links are rendered; anything else (javascript:, data:) is dropped. */
export function safeExternalUrl(raw: string | null | undefined): string | undefined {
  if (!raw) return undefined;
  try {
    const url = new URL(raw);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : undefined;
  } catch {
    return undefined;
  }
}
