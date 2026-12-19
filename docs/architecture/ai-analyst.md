# AI Intelligence Analyst

| | |
|---|---|
| Status | **Implemented** ([ADR-0026](../decisions/0026-grounded-ai-analyst.md)) |
| Code | `apps/api/src/worldnexus/modules/analysis/analyst.py`, `analyst_router.py`; `apps/web/src/features/analyst/` |
| Endpoint | `POST /api/v1/analysis/ask` |
| UI | `/ai-intelligence` |

The analyst answers questions from the evidence passages the intelligence
pipeline ([intelligence-pipeline.md](intelligence-pipeline.md)) stored. It
never answers from outside knowledge: when nothing stored matches, it says so.

## Flow

```text
question ──► parse (window, countries, category, terms, intent)
        ──► retrieve current evidence passages (full-text, time, country)
            + stored event links (same incident, relationship questions)
        ──► nothing found? ─► mode "no_evidence": a notice, no model call
        ──► model configured and enabled?
              yes ─► grounded prompt ─► JSON answer ─► citation check
                       └─ any failure ─► search mode, reason recorded
              no  ─► search mode: best passages quoted
        ──► limitations ─► audit row ─► answer
```

## Request and answer

```json
POST /api/v1/analysis/ask
{"question": "Summarize recent earthquake developments.", "event_ids": []}
```

`event_ids` (at most two) asks about chosen events: with two, the analyst
explains their stored relationship, if any. The page reads them from
`/ai-intelligence?events=<id>,<id>`.

The answer (`data` of the usual envelope):

| Field | Meaning |
|---|---|
| `mode` | `model` (a configured model wrote it; citations validated), `search` (no model: best passages quoted), `no_evidence` (nothing stored matches) |
| `sentences[]` | `text`, `kind` and `citations` (`P1`, `P2`…) |
| `citations[]` | one per cited passage: source name and URL, `published_at` (null when the source gave none), `retrieved_at`, excerpt, passage, record and event ids, `instruction_like` |
| `limitations[]` | what the answer cannot establish (always present) |
| `insufficient_evidence` | the evidence does not answer the question fully |
| `interpreted` | how the question was read: window, countries, category, intent, terms |
| `model`, `prompt_version`, `fallback_reason`, `generated_at` | provenance |

Sentence kinds:

| Kind | Written by | Meaning |
|---|---|---|
| `fact` | model | stated by the cited source |
| `inference` | model | the model's reasoning from cited passages |
| `source_quote` | WorldNexus | a passage quoted verbatim with its source and date |
| `finding` | WorldNexus | a stored rule result (same incident, shared actor, co-located); never causal |
| `notice` | WorldNexus | about the answer itself (no evidence, insufficient evidence); no citations |

## Reading the question

`parse_question` is pure and deterministic:

- **Window:** "today", "last 24 hours" → 1 day; "yesterday" → 2 days; "this
  week" → 7 days; "this month" → 30 days; "this year" → 365 days; otherwise
  7 days. The window applies to the event time, else publication, else
  retrieval time.
- **Countries:** ISO 3166 names, codes and demonyms in the question
  (`geo` module); a hard filter on the passage's countries.
- **Category:** the rule classifier's category for the question's words; it
  widens the search (OR with the terms).
- **Intent:** `relationship` with two chosen events, `same_incident` for
  "same incident / same event / duplicate" wording, otherwise `overview`.
- **Terms:** up to 12 non-stopword words, used with `websearch_to_tsquery`.

## Safety

- Passages and the question go to the model as quoted data; passages that
  read like instructions are flagged in the prompt and shown with an
  "Instruction-like text" badge.
- Citations must name retrieved passages; any unknown or missing citation,
  schema mismatch, refusal or provider error discards the whole model answer.
- A cited passage is shown with its source, publication date and retrieval
  date, so a reader can check the claim.
- Model credentials never leave the backend. The page renders text only and
  links only `http(s)` URLs, with `rel="noopener noreferrer"`.
- Requests are limited per client IP per minute (429 with code
  `rate_limited`); answers are `Cache-Control: no-store`.
- Every answer is recorded in `analysis_analyst_answer` with the passages
  retrieved and cited.
- A cited source that belongs to an event has an **Evidence** button that
  opens the event's claims and evidence ([evidence-verification.md](evidence-verification.md)),
  and a **Related events** button that opens its knowledge graph of
  cross-category correlations ([event-correlation.md](event-correlation.md)).

## Configuration

| Setting | Meaning |
|---|---|
| `ANALYSIS_LLM_ANALYST` | let the configured model write answers (default `false`: search mode) |
| `ANALYST_RATE_LIMIT_PER_MINUTE` | questions per client IP per minute (default 20, `0` disables) |
| `ANALYSIS_LLM_*` | provider, model, key, timeout ([intelligence-pipeline.md](intelligence-pipeline.md#language-models)) |

## Known limits

- A citation check proves a cited passage exists, not that it supports the
  sentence. The evidence engine assesses stored claims (counts, magnitudes,
  summaries), not the sentences of an analyst answer.
- Full-text search is English-stemmed and keyword-based; paraphrases and
  non-English records match less well.
- Only records the pipeline has processed into evidence passages can be found.
- Rate limiting by IP is coarse behind shared proxies.

## Tests

- `apps/api/tests/unit/analysis/test_analyst.py`: parsing of the example
  questions, search answers with dates, findings, limitations, prompt quoting,
  and model answers with invented, missing or malformed citations.
- `apps/api/tests/integration/db/test_analysis_pipeline.py` (`-k analyst`):
  end to end on PostGIS with synthetic records: no evidence (no model call),
  search mode, validated and rejected model answers, same-incident and
  relationship questions, instruction-like sources, API validation and rate limit.
- `apps/web/src/features/analyst/*.test.ts(x)`: rendering, kinds, unsafe
  links, rate-limit message, selected events.
