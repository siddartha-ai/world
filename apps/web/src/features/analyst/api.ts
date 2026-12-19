import { useMutation } from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "@/lib/api";

export type AnalystAnswer = Schemas["Answer"];
export type AnswerSentence = Schemas["AnswerSentence"];
export type AnswerCitation = Schemas["Citation"];

export interface AskInput {
  question: string;
  eventIds?: readonly string[];
}

/** Asks the grounded analyst (POST /api/v1/analysis/ask). Answers are never cached. */
export function useAskAnalyst() {
  return useMutation({
    mutationKey: ["analysis", "ask"],
    mutationFn: ({ question, eventIds = [] }: AskInput) =>
      unwrap(
        api.POST("/api/v1/analysis/ask", {
          body: { question, event_ids: [...eventIds] },
        }),
      ),
  });
}
