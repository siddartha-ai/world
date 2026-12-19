# ADR-0026: Grounded AI Intelligence Analyst

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

The project owner asked for an AI Intelligence Analyst that answers questions
such as "What major events are affecting India today?", "Summarize recent
earthquake developments.", "Which reports describe the same incident?" or
"Explain the relationship between two events." from stored, approved source
records. The flow they described: question → retrieve events and records →
retrieve evidence passages → build grounded context → generate with a
configured model → validate references → answer with citations and
limitations. It must never fabricate citations, never pretend to know current
events without retrieved data, show publication dates, separate fact from
inference, say when evidence is insufficient, resist prompt injection, keep
credentials on the backend, support configurable providers, offer a no-model
fallback for basic searches, and come with a conversational UI and tests for
hallucination resistance and citation correctness. It builds on the pipeline
([ADR-0024](0024-intelligence-processing-pipeline.md)) and extraction
([ADR-0025](0025-ai-assisted-extraction.md)), and finalizes the parts of
[ADR-0014](0014-ai-analysis-boundary.md) that concern question answering.

## Decision

1. **Retrieval is from stored evidence passages only.** `analysis/analyst.py`
   parses the question deterministically (time window from words such as
   "today" or "this week", default 7 days; ISO countries; a rule category;
   search terms; intent `overview`, `same_incident` or `relationship`) and
   searches current `analysis_evidence_passage` rows with PostgreSQL full-text
   search (`websearch_to_tsquery`, `ts_rank`), filtered by time and country.
   Countries are a hard filter; terms and category widen each other. A
   question with nothing to search for returns nothing rather than arbitrary
   records. At most 12 passages are used.
2. **No evidence, no answer.** When nothing matches, the answer is mode
   `no_evidence` with a notice that WorldNexus has no matching records and
   does not use outside knowledge. No model is called.
3. **The model is optional and off by default.** `ANALYSIS_LLM_ANALYST=true`
   plus a configured `ANALYSIS_LLM_PROVIDER` (Anthropic or any
   OpenAI-compatible server, through the existing `LLMProvider` interface)
   turns it on. Credentials stay in backend settings; the browser only calls
   `POST /api/v1/analysis/ask`.
4. **Grounded prompt, untrusted content quoted.** The system prompt is the
   shared `GROUNDING_RULES`. Passages are numbered `P1…Pn` with source name,
   publication and retrieval dates, markup neutralized, and passages that read
   like instructions marked as such. The question itself is quoted as coming
   from a user, not a source.
5. **Citations are validated, not trusted.** The model must return JSON:
   sentences labelled `fact` or `inference`, each citing passages, plus
   `insufficient_evidence` and limitations. Any citation of an unknown passage,
   any sentence without a citation, a schema mismatch, a refusal or a provider
   error rejects the whole model answer; the analyst then falls back to
   search mode and records why (`fallback_reason`). Partial answers are never
   repaired by dropping sentences.
6. **Search mode is the no-model answer.** It quotes the best passages, each
   citing itself, with source name and publication date ("publication date
   unknown" when the source gave none).
7. **Stored relationships, never inferred ones.** For `same_incident` and
   `relationship` questions, stored `analysis_event_link` rows between the
   retrieved events become `finding` sentences that cite passages from both
   events and say they are rule results, not causal claims. When two chosen
   events have no stored link, the answer says so and infers nothing.
8. **Every answer states its limits.** Limitations always say that answers
   use only stored records, which can be incomplete and are not verified by
   being stored, and which time window and countries were searched; plus
   notes for instruction-like passages, search mode and missing relationships.
9. **Audited and rate-limited.** Each answer stores a row in
   `analysis_analyst_answer` (question, mode, model, prompt version, parsed
   question, retrieved and cited passage ids, insufficient-evidence flag,
   fallback reason; migration 0008). Requests are limited per client IP per
   minute through Redis (`ANALYST_RATE_LIMIT_PER_MINUTE`, default 20; the
   limiter fails open and logs if Redis is down). Responses are `no-store`.
10. **The UI renders text only.** `features/analyst` at `/ai-intelligence`
    shows each sentence with its kind (Fact, Inference, Quote, WorldNexus
    finding, Notice), citation links to a sources list with publication and
    retrieval dates, the mode (model name or "no model"), an
    insufficient-evidence callout and the limitations. Only `http(s)` source
    links are rendered, with `rel="noopener noreferrer"`.

## Consequences

- With no model configured the analyst is a cited passage search: useful,
  reproducible, and honest about not being an analysis.
- A model can still write a wrong sentence that cites a real passage; the
  citation check proves the passage exists, not that it supports the claim.
  Kinds, quoted sources and the audit row make such errors visible and
  traceable. Claim-level support checking is the evidence engine's job
  (ADR-0027).
- Questions are answered synchronously in the API request rather than on the
  `analysis` Celery queue that ADR-0014 names for AI jobs: a person is waiting
  for the answer, the work is one bounded model call, and the provider
  timeout from settings bounds it. Batch AI work stays on the queue.
- Notices (no evidence, insufficient evidence) carry no citations; they are
  statements about the answer, not AI claims about the world, so ADR-0014's
  "no output without citations" still holds for claims.
- Rate limiting by client IP is coarse behind a shared proxy; deployments
  behind a reverse proxy should forward the client address (uvicorn
  `--proxy-headers`).
- Full-text search is English-stemmed; non-English records match less well.

## Alternatives considered

- **Vector search with embeddings.** Better recall for paraphrases, but it
  needs an embedding model and a new extension or store; PostgreSQL full-text
  search covers the walking skeleton and keeps retrieval deterministic.
- **Let the model answer without retrieved passages when none match.** It
  would present training-data knowledge as current events; rejected outright.
- **Drop only the badly cited sentences.** It could leave a misleading
  answer that reads complete; rejecting the whole answer is safer.
- **Stream answers token by token.** Citations can only be validated on the
  whole answer, so streaming would show unvalidated text.
