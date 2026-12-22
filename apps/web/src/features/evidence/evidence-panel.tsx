import { ExternalLink } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { safeExternalUrl } from "@/lib/url";
import {
  useEventEvidence,
  type EvidenceClaim,
  type EvidenceItem,
  type RecordText,
  type RecordTranslation,
} from "./api";
import { CLAIM_BASIS, CLAIM_STATUS, EVIDENCE_LABEL, QUALITY_FLAGS, STANCE, shown } from "./labels";

type RecordTexts = ReadonlyMap<string, RecordText>;

/**
 * Every current claim about one event, with the records behind it: supporting,
 * contradicting and context evidence, independent origins and assessment history.
 * Source text is rendered as text only. Excerpts are always the original text; a
 * machine translation is shown apart from it and labelled as one (ADR-0039).
 */
export function EvidencePanel({ eventId }: { eventId: string }) {
  const query = useEventEvidence(eventId);
  if (query.isPending) {
    return (
      <div className="flex flex-col gap-2" aria-busy="true">
        <Skeleton className="h-5 w-48" />
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-20 w-full" />
      </div>
    );
  }
  if (query.isError) {
    const error = query.error instanceof ApiError ? query.error : undefined;
    return (
      <ErrorState
        density="compact"
        title={error?.status === 404 ? "Event not found" : "Evidence could not be loaded"}
        description={error?.message}
        reference={error?.requestId}
        action={
          <Button size="sm" onClick={() => void query.refetch()}>
            Retry
          </Button>
        }
      />
    );
  }
  const data = query.data;
  const texts: RecordTexts = new Map((data.records ?? []).map((r) => [r.source_record_id, r]));
  if (data.claims.length === 0) {
    return (
      <EmptyState
        density="compact"
        kind="empty"
        title="No claims assessed yet"
        description="Claims appear once the intelligence pipeline has processed this event's records."
      />
    );
  }
  return (
    <div className="flex flex-col gap-4">
      <p className="type-small text-foreground-muted">
        {data.reports} {data.reports === 1 ? "report" : "reports"} from{" "}
        <strong className="text-foreground">
          {data.origins.length} independent {data.origins.length === 1 ? "origin" : "origins"}
        </strong>
        . Copies of one report (same publisher, syndicated text, one wire story or press release)
        count once.
        {data.assessed_at ? ` Assessed ${formatDateTime(data.assessed_at)}.` : null}
      </p>
      <ul className="flex flex-col gap-3" aria-label="Claims">
        {data.claims.map((claim) => (
          <ClaimCard key={claim.id} claim={claim} texts={texts} />
        ))}
      </ul>
    </div>
  );
}

function ClaimCard({ claim, texts }: { claim: EvidenceClaim; texts: RecordTexts }) {
  const status = shown(CLAIM_STATUS, claim.status);
  const basis = shown(CLAIM_BASIS, claim.basis);
  const groups = (["supports", "refutes", "context"] as const)
    .map((stance) => ({ stance, items: claim.evidence.filter((e) => e.stance === stance) }))
    .filter((g) => g.items.length > 0);
  return (
    <li className="flex flex-col gap-2 rounded-md border border-border bg-surface-1 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={status.tone} title={status.help}>
          {status.label}
        </Badge>
        <Badge tone={basis.tone} size="sm" title={basis.help}>
          {basis.label}
        </Badge>
        {claim.confidence !== null ? (
          <span className="type-small text-foreground-subtle">
            Confidence {Math.round(claim.confidence * 100)}%
          </span>
        ) : null}
      </div>
      <p className="text-sm font-medium text-foreground">{claim.statement}</p>
      {claim.confidence_rationale ? (
        <p className="type-small text-foreground-muted">{claim.confidence_rationale}</p>
      ) : null}
      {claim.basis === "ai_inference" && claim.model_name ? (
        <p className="type-small text-foreground-subtle">
          Written by {claim.model_name}
          {claim.prompt_version ? ` (prompt ${claim.prompt_version})` : ""}.
        </p>
      ) : null}
      {groups.map(({ stance, items }) => (
        <section key={stance} aria-label={`${STANCE[stance] ?? stance} evidence`}>
          <h4 className="type-small font-medium text-foreground-muted">
            {STANCE[stance] ?? stance} ({items.length})
          </h4>
          <ul className="mt-1 flex flex-col gap-2">
            {items.map((item) => (
              <EvidenceRow
                key={`${stance}-${item.source_record_id}`}
                item={item}
                text={texts.get(item.source_record_id)}
              />
            ))}
          </ul>
        </section>
      ))}
      {claim.history.length > 0 ? (
        <details className="type-small text-foreground-muted">
          <summary className="cursor-pointer rounded-sm focus-visible:focus-ring">
            History ({claim.history.length})
          </summary>
          <ol className="mt-1 flex flex-col gap-1 pl-4">
            {claim.history.map((h, i) => (
              <li key={i}>
                <span className="text-foreground">{formatDateTime(h.at)}</span>:{" "}
                {shown(CLAIM_STATUS, h.status).label}
                {h.is_current ? "" : " (no longer current)"}. {h.reason}
              </li>
            ))}
          </ol>
        </details>
      ) : null}
    </li>
  );
}

/** A BCP 47 tag for the lang attribute, or undefined when the language is unknown. */
function langAttribute(tag: string | undefined): string | undefined {
  return tag && !tag.startsWith("und") ? tag : undefined;
}

function EvidenceRow({ item, text }: { item: EvidenceItem; text: RecordText | undefined }) {
  const label = shown(EVIDENCE_LABEL, item.label);
  const url = safeExternalUrl(item.source_url);
  const original = langAttribute(text?.language);
  const foreign = original !== undefined && original !== "en";
  return (
    <li className="flex flex-col gap-1 border-l-2 border-border pl-2">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge tone={label.tone} size="sm" title={label.help}>
          {label.label}
        </Badge>
        <span className="text-foreground">{item.source_name}</span>
        {url ? (
          <a
            href={url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-accent hover:underline focus-visible:focus-ring"
          >
            Open
            <ExternalLink aria-hidden="true" className="size-3" />
            <span className="sr-only">(opens in a new tab)</span>
          </a>
        ) : null}
        {item.quality ? (
          <span className="type-small text-foreground-subtle">Quality: {item.quality}</span>
        ) : null}
      </div>
      <p className="type-small text-foreground-subtle">
        Published {item.published_at ? formatDateTime(item.published_at) : "date unknown"}
        {item.retrieved_at ? ` · Retrieved ${formatDateTime(item.retrieved_at)}` : ""}
      </p>
      {foreign ? (
        <p className="type-small text-foreground-muted">
          Original in {text?.language_name ?? text?.language}
        </p>
      ) : null}
      {item.excerpt ? (
        <blockquote lang={original} className="type-small text-foreground">
          {item.excerpt}
        </blockquote>
      ) : null}
      {text?.translations.map((translation) => (
        <MachineTranslation key={translation.target_language} translation={translation} />
      ))}
      {item.origin_note ? (
        <p className="type-small text-foreground-muted">Origin: {item.origin_note}</p>
      ) : null}
      {item.quality_flags.length > 0 ? (
        <ul className="flex flex-wrap gap-1" aria-label="Quality notes">
          {item.quality_flags.map((flag) => (
            <li key={flag}>
              <Badge tone="outline" size="sm">
                {QUALITY_FLAGS[flag] ?? flag}
              </Badge>
            </li>
          ))}
        </ul>
      ) : null}
    </li>
  );
}

const CHECK_PROBLEMS: Record<string, string> = {
  numbers_preserved: "a number from the original is missing",
  length_plausible: "its length is implausible",
  changed: "it is the original text unchanged",
};

function failedChecks(translation: RecordTranslation): string[] {
  return Object.entries(CHECK_PROBLEMS)
    .filter(([check]) => translation.checks[check] === false)
    .map(([, problem]) => problem);
}

/** A labelled machine translation of the whole record, kept apart from the original. */
function MachineTranslation({ translation }: { translation: RecordTranslation }) {
  const problems = failedChecks(translation);
  return (
    <details className="type-small text-foreground-muted">
      <summary className="cursor-pointer rounded-sm focus-visible:focus-ring">
        Machine translation ({translation.target_language}) by {translation.model_name}
        {translation.passed_checks ? null : (
          <Badge tone="warning" size="sm" className="ml-2">
            Failed checks
          </Badge>
        )}
      </summary>
      <div className="mt-1 flex flex-col gap-1">
        <p>
          Translated by a language model (prompt {translation.prompt_version}) from the whole
          record. It is not evidence: the excerpt above is the original text.
        </p>
        {problems.length > 0 ? <p>Not trusted: {problems.join("; ")}.</p> : null}
        <blockquote lang={langAttribute(translation.target_language)} className="text-foreground">
          {translation.text}
        </blockquote>
      </div>
    </details>
  );
}
