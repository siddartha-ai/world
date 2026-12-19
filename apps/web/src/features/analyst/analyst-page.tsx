import { BrainCircuit, ExternalLink, Send, X } from "lucide-react";
import { useId, useMemo, useRef, useState, type KeyboardEvent, type SyntheticEvent } from "react";
import { useSearchParams } from "react-router";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { CorrelationsDrawer } from "@/features/correlations";
import { EvidenceDrawer } from "@/features/evidence";
import { PageContainer, PageHeader } from "@/features/shell";
import { ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useAskAnalyst, type AnalystAnswer, type AnswerCitation } from "./api";
import {
  EXAMPLE_QUESTIONS,
  MAX_QUESTION_LENGTH,
  MIN_QUESTION_LENGTH,
  SENTENCE_KINDS,
  describeMode,
  parseEventIds,
  safeExternalUrl,
} from "./answer";

interface Turn {
  id: number;
  question: string;
  answer?: AnalystAnswer;
  error?: unknown;
}

export function AnalystPage() {
  const [params, setParams] = useSearchParams();
  const eventIds = useMemo(() => parseEventIds(params.get("events")), [params]);
  const [turns, setTurns] = useState<Turn[]>([]);
  const nextId = useRef(1);
  const ask = useAskAnalyst();

  function submit(question: string) {
    const id = nextId.current++;
    setTurns((t) => [...t, { id, question }]);
    ask.mutate(
      { question, eventIds },
      {
        onSuccess: (answer) => {
          setTurns((t) => t.map((turn) => (turn.id === id ? { ...turn, answer } : turn)));
        },
        onError: (error) => {
          setTurns((t) => t.map((turn) => (turn.id === id ? { ...turn, error } : turn)));
        },
      },
    );
  }

  function clearEvents() {
    const next = new URLSearchParams(params);
    next.delete("events");
    setParams(next, { replace: true });
  }

  return (
    <PageContainer>
      <PageHeader
        title="AI Intelligence"
        icon={<BrainCircuit aria-hidden="true" />}
        description="Ask about events in the source records WorldNexus has stored. Every answer cites the records it used, shows their publication dates and says what it could not establish. Nothing comes from outside knowledge."
      />

      <section aria-label="Conversation" className="flex flex-col gap-4">
        {turns.length === 0 ? (
          <Card>
            <CardContent>
              <EmptyState
                title="Ask a question about stored events"
                description="Put the place, topic and time span in the question: the country and time filters at the top do not apply here. Without a model configured, you get the best-matching passages, quoted."
                action={
                  <div className="flex flex-wrap justify-center gap-2">
                    {EXAMPLE_QUESTIONS.map((q) => (
                      <Button
                        key={q}
                        size="sm"
                        variant="outline"
                        disabled={ask.isPending}
                        onClick={() => {
                          submit(q);
                        }}
                      >
                        {q}
                      </Button>
                    ))}
                  </div>
                }
              />
            </CardContent>
          </Card>
        ) : (
          <ol className="flex flex-col gap-4" aria-live="polite">
            {turns.map((turn) => (
              <li key={turn.id} className="flex flex-col gap-2">
                <p className="self-end rounded-lg bg-surface-3 px-3 py-2 text-sm text-foreground">
                  <span className="sr-only">You asked: </span>
                  {turn.question}
                </p>
                <TurnAnswer turn={turn} />
              </li>
            ))}
          </ol>
        )}
      </section>

      <QuestionForm
        pending={ask.isPending}
        eventIds={eventIds}
        onClearEvents={clearEvents}
        onSubmit={submit}
      />
    </PageContainer>
  );
}

function QuestionForm({
  pending,
  eventIds,
  onClearEvents,
  onSubmit,
}: {
  pending: boolean;
  eventIds: string[];
  onClearEvents: () => void;
  onSubmit: (question: string) => void;
}) {
  const id = useId();
  const [value, setValue] = useState("");
  const question = value.trim();
  const valid = question.length >= MIN_QUESTION_LENGTH;

  function send(event?: SyntheticEvent) {
    event?.preventDefault();
    if (!valid || pending) return;
    onSubmit(question);
    setValue("");
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) send(event);
  }

  return (
    <form
      onSubmit={send}
      className="sticky bottom-0 flex flex-col gap-2 rounded-lg border border-border bg-surface-2 p-3"
    >
      {eventIds.length > 0 ? (
        <div className="flex items-center gap-2 text-sm text-foreground-muted">
          <Badge tone="info">
            {eventIds.length === 1
              ? "1 event selected"
              : `${String(eventIds.length)} events selected`}
          </Badge>
          <span>Questions are answered from these events’ records.</span>
          <Button
            size="icon-xs"
            variant="ghost"
            aria-label="Clear selected events"
            onClick={onClearEvents}
          >
            <X aria-hidden="true" />
          </Button>
        </div>
      ) : null}
      <label htmlFor={`${id}-q`} className="type-small text-foreground-muted">
        Question
      </label>
      <div className="flex items-end gap-2">
        <textarea
          id={`${id}-q`}
          rows={2}
          maxLength={MAX_QUESTION_LENGTH}
          value={value}
          onChange={(e) => {
            setValue(e.target.value);
          }}
          onKeyDown={onKeyDown}
          aria-describedby={`${id}-hint`}
          placeholder="What major events are affecting India today?"
          className="min-h-16 flex-1 resize-y rounded-md border border-border bg-surface-1 px-3 py-2 text-sm text-foreground placeholder:text-foreground-subtle focus-visible:focus-ring"
        />
        <Button type="submit" variant="primary" loading={pending} disabled={!valid}>
          <Send aria-hidden="true" />
          Ask
        </Button>
      </div>
      <p id={`${id}-hint`} className="type-small text-foreground-subtle">
        Enter to ask, Shift+Enter for a new line. {question.length}/{MAX_QUESTION_LENGTH}
      </p>
    </form>
  );
}

function TurnAnswer({ turn }: { turn: Turn }) {
  if (turn.error !== undefined) return <AnswerError error={turn.error} />;
  if (!turn.answer) {
    return (
      <p className="type-small text-foreground-muted" aria-busy="true">
        Searching stored records…
      </p>
    );
  }
  return <AnswerCard answer={turn.answer} turnId={turn.id} />;
}

function AnswerError({ error }: { error: unknown }) {
  const apiError = error instanceof ApiError ? error : undefined;
  if (apiError?.status === 429) {
    return (
      <ErrorState
        density="compact"
        title="Too many questions at once"
        description="The analyst limits how often it can be asked. Wait a minute, then ask again."
        reference={apiError.requestId}
      />
    );
  }
  return (
    <ErrorState
      density="compact"
      title="The question could not be answered"
      description={apiError?.message ?? "The WorldNexus API could not be reached."}
      reference={apiError?.requestId}
    />
  );
}

function AnswerCard({ answer, turnId }: { answer: AnalystAnswer; turnId: number }) {
  const mode = describeMode(answer);
  const anchor = (cid: string) => `answer-${String(turnId)}-${cid}`;
  return (
    <Card aria-label="Answer">
      <CardContent className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={mode.tone}>{mode.label}</Badge>
          <span className="type-small text-foreground-subtle">
            Answered {formatDateTime(answer.generated_at)}
          </span>
        </div>

        {answer.insufficient_evidence ? (
          <p
            role="note"
            className="rounded-md border border-border bg-warning-subtle px-3 py-2 text-sm text-warning"
          >
            The stored evidence is not enough to answer this fully.
          </p>
        ) : null}

        {answer.fallback_reason ? (
          <p className="type-small text-foreground-muted">
            The model’s answer was not used ({answer.fallback_reason}), so these are the matching
            passages instead.
          </p>
        ) : null}

        {answer.sentences.length > 0 ? (
          <ul className="flex flex-col gap-2">
            {answer.sentences.map((s, i) => {
              const kind = SENTENCE_KINDS[s.kind];
              return (
                <li key={i} className="flex flex-wrap items-baseline gap-2 text-sm text-foreground">
                  <Badge tone={kind.tone} size="sm" title={kind.help}>
                    {kind.label}
                  </Badge>
                  <span className="min-w-0 flex-1">{s.text}</span>
                  {(s.citations ?? []).map((cid) => (
                    <a
                      key={cid}
                      href={`#${anchor(cid)}`}
                      className="type-data rounded-sm px-1 text-accent hover:underline focus-visible:focus-ring"
                      aria-label={`Source ${cid}`}
                    >
                      [{cid}]
                    </a>
                  ))}
                </li>
              );
            })}
          </ul>
        ) : null}

        {answer.citations.length > 0 ? (
          <section aria-label="Sources" className="flex flex-col gap-2">
            <h2 className="type-title text-foreground">Sources</h2>
            <ol className="flex flex-col gap-2">
              {answer.citations.map((c) => (
                <SourceItem key={c.id} citation={c} anchorId={anchor(c.id)} />
              ))}
            </ol>
          </section>
        ) : null}

        {answer.limitations.length > 0 ? (
          <section aria-label="Limitations" className="flex flex-col gap-1">
            <h2 className="type-title text-foreground">Limitations</h2>
            <ul className="list-disc pl-5 type-small text-foreground-muted">
              {answer.limitations.map((note, i) => (
                <li key={i}>{note}</li>
              ))}
            </ul>
          </section>
        ) : null}
      </CardContent>
    </Card>
  );
}

function SourceItem({ citation, anchorId }: { citation: AnswerCitation; anchorId: string }) {
  const url = safeExternalUrl(citation.source_url);
  return (
    <li
      id={anchorId}
      tabIndex={-1}
      className="flex flex-col gap-1 rounded-md border border-border bg-surface-1 p-2 focus-visible:focus-ring"
    >
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="type-data text-foreground-subtle">{citation.id}</span>
        <span className="font-medium text-foreground">{citation.source_name}</span>
        {citation.instruction_like ? (
          <Badge
            tone="warning"
            size="sm"
            title="This passage contains text that reads like instructions. It was treated as data."
          >
            Instruction-like text
          </Badge>
        ) : null}
        {url ? (
          <a
            href={url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-accent hover:underline focus-visible:focus-ring"
          >
            Open source
            <ExternalLink aria-hidden="true" className="size-3" />
            <span className="sr-only">(opens in a new tab)</span>
          </a>
        ) : null}
        {citation.event_id ? (
          <>
            <EvidenceDrawer eventId={citation.event_id} />
            <CorrelationsDrawer eventId={citation.event_id} />
          </>
        ) : null}
      </div>
      <p className="type-small text-foreground-muted">
        Published {citation.published_at ? formatDateTime(citation.published_at) : "date unknown"} ·
        Retrieved {formatDateTime(citation.retrieved_at)}
      </p>
      <blockquote className="border-l-2 border-border pl-2 type-small text-foreground">
        {citation.excerpt}
      </blockquote>
    </li>
  );
}
