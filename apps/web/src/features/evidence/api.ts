import { useQuery } from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "@/lib/api";

export type EventEvidence = Schemas["EventEvidence"];
export type EvidenceClaim = Schemas["ClaimOut"];
export type EvidenceItem = Schemas["EvidenceOut"];
export type RecordText = Schemas["RecordTextOut"];
export type RecordTranslation = Schemas["TranslationOut"];

export const evidenceKeys = {
  event: (eventId: string) => ["analysis", "evidence", eventId] as const,
};

/** Claims about one event, with supporting and contradicting records (ADR-0027). */
export function useEventEvidence(eventId: string | undefined) {
  return useQuery({
    queryKey: evidenceKeys.event(eventId ?? ""),
    enabled: Boolean(eventId),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/analysis/events/{event_id}/evidence", {
          params: { path: { event_id: eventId ?? "" } },
          signal,
        }),
      ),
  });
}
