# Intelligence processing pipeline

How stored source records become classified, entity-tagged, linked and
summarized intelligence. Decision record:
[ADR-0024](../decisions/0024-intelligence-processing-pipeline.md). Code:
`apps/api/src/worldnexus/modules/analysis/`.

```
sources_source_record ──change feed──▶ analysis_processing_job (one per record version)
                                          │  claimed with FOR UPDATE SKIP LOCKED
                                          ▼
 extraction → normalization → interpretation → classification → entities
            → deduplication → relationships → evidence → summaries → verification
            → correlation
   (each stage: own transaction, own analysis_stage_run row, own version)
```

## Where it runs

| How | Command |
|---|---|
| Scheduled | Celery beat entry `analysis:pipeline` every `ANALYSIS_PIPELINE_INTERVAL_SECONDS` (default 60) → task `analysis.run_pipeline` on the `analysis` queue, served by the `analysis-worker` compose service |
| By hand | `make analyze ARGS=evaluate` (score extraction on the evaluation set), `make analyze` (one batch), `make analyze ARGS="run --until-empty"`, `make analyze ARGS=backfill` (enqueue every stored record), `make analyze ARGS=status`, `make analyze ARGS="retry --dead"`, `make analyze ARGS=correlations` (re-evaluate expired correlations) |
| Admin API | `/api/v1/admin/pipeline*`, see below |

Set `ANALYSIS_PIPELINE_ENABLED=false` to stop scheduling. The pipeline needs no
language model; with `ANALYSIS_LLM_PROVIDER=none` (the default) every stage is
rule-based and deterministic.

## Jobs

- **Key:** `(source_record_id, content_hash, pipeline_version)`, unique.
  Enqueueing the same content twice does nothing; a changed record or a new
  `PIPELINE_VERSION` gets a new job. `PIPELINE_VERSION` is `p1-` plus every
  stage version, e.g. `p1-x1-n2-z1-i1c1r3f1p1-k3-t2-d1-l1-v1-s1-y1-r1`.
- **Change feed:** a cursor (`analysis_pipeline_cursor`) over the records'
  `(updated_at, id)`, re-reading the last 10 minutes so late commits are not
  missed. Only `valid` records are enqueued.
- **Statuses:** `pending` → `running` → `succeeded`, or `failed` (retried
  after 1, 2, 4... minutes, at most 6 h) → `dead` after
  `ANALYSIS_PIPELINE_MAX_ATTEMPTS` (default 5). `superseded` when the record
  changed or was quarantined before the job ran. A `running` job whose lock is
  older than 30 minutes is claimed again (its worker is assumed gone).
- **Stage runs:** every attempt of every stage is an `analysis_stage_run` row
  with status, version, output JSON, error class and message, and timings. A
  retry reuses stages that already succeeded at the same version.
- **Errors** store the exception class and a bounded message, never source
  text or credentials.

## Stages

| Stage | Version | Reads | Writes |
|---|---|---|---|
| `extraction` | x1 | the raw payload (known keys per source, or title/description/body fields) and the events made from the record | field list in its stage output |
| `normalization` | n2 | extracted fields | `analysis_record_content`: original fields, Unicode-normalized text, its hash, BCP 47 language from script or function words (`en`, `es`, `ko`, `und`, `und-Cyrl`...; [multilingual.md](multilingual.md)) |
| `translation` | z1 + prompt `translate-v1` | normalized text in a language other than English; the model only with `ANALYSIS_LLM_TRANSLATE=true` | `analysis_translation`: a labelled English machine translation with reference-free checks; read by nothing downstream ([ADR-0039](../decisions/0039-multilingual-intelligence.md)) |
| `interpretation` | i1 + rules c1r3f1 + prompt `extract-p1` | normalized text and its language, source-supplied actors and places; the model only with `ANALYSIS_LLM_EXTRACTION=true` | `analysis_extraction_run` (method, model, versions, event time, uncertain fields, rejected model items, fallback reason) and `analysis_statement` (verbatim key statements, modality); see [ADR-0025](../decisions/0025-ai-assisted-extraction.md) |
| `classification` | k3 | event categories from the source; else the interpretation's category; enabled plugin classifiers' suggestions are recorded and may fill an empty result ([plugins](../plugins/README.md)) | `analysis_classification` (category, subcategory, method `source`/`model`/`rule`/`plugin`/`none`, confidence, uncertain flag, matched cues, plugin suggestions) |
| `entities` | t2 | the interpretation's entities | `analysis_extracted_entity` (type, surface text exactly as written, offsets, normalized value, confidence, uncertain flag, method `rule`/`model`/`source`/`gazetteer`) |
| `deduplication` | d1 | ADR-0021 clusters and decisions for the record's events | stage output (cluster ids, peers); no new grouping |
| `relationships` | l1 | clusters, PostGIS distance, shared actors | `analysis_event_link` (`same_incident`, `possibly_same_incident`, `shared_actor`, `co_located`, with rationale) |
| `evidence` | v1 | normalized text | `analysis_evidence_passage` (sentence-aligned passages up to 1200 chars, offsets, full-text vector, `instruction_like` flag) |
| `summaries` | s1 (prompt `summary-p1`) | event digests and passages | `analysis_event_summary` + one `analysis_claim` per sentence + `analysis_claim_evidence` links to source records |
| `verification` | y1 | the event group's records, key statements and summary claims | source-reported claims, labelled and graded evidence with origins, claim status, confidence and `analysis_claim_history`; see [evidence-verification.md](evidence-verification.md) |
| `correlation` | r1 | candidate events of compatible categories (time, place, shared actors), their text and extracted entities | `analysis_event_correlation` (driver → exposed, relation type, label, confidence, evidence, explanation, expiry; stale ones switched off); see [event-correlation.md](event-correlation.md) |

Rules in brief:

- **Interpretation:** one extractor (`assisted.py`) produces category,
  entities, event time and key statements, from the rules or, when enabled,
  from a model whose answer is verified against the text: anything not written
  in the text is rejected with a reason, categories must be taxonomy codes,
  and a statement's modality is the weaker of the model's and the rules', so
  speculation is never stored as fact. Quality is measured in
  [extraction-evaluation.md](extraction-evaluation.md).
- **Classification:** the source's own category wins. Otherwise each taxonomy
  subcategory has keyword cues; the best-scoring subcategory wins, a tie gives
  no category, and a single cue is marked uncertain.
- **Entities:** countries (ISO, via `geo`), organizations (with acronyms),
  companies (by legal suffix), people (by title), locations (marked
  uncertain), industries, and dates (ISO, "March 3, 2026", "3 March 2026";
  relative dates such as "yesterday" are kept but uncertain). Nothing is
  returned that is not in the text or supplied by the source.
- **Relationships:** a shared country never links events; no link claims
  causation. `shared_actor` needs the same organization or person within
  72 h; `co_located` needs both locations precise enough and within 50 km and
  48 h.
- **Summaries:** a fixed template states which source reported the event,
  its classification, severity, time, place and countries, and how many
  reports are grouped with it; each sentence is a claim linked to its source
  records. With
  `ANALYSIS_LLM_SUMMARIES=true` and a provider configured, a model writes the
  summary instead; its JSON must validate and cite only the passages it was
  given, or the template is used and the reason stored.

## Provenance and versions

Nothing in `sources_*` or `events_*` is written by the pipeline. Every derived
row carries the job id and how it was produced (method `source` or `rule`;
summaries and claims: producer `rule`, `ai` or `human`) with the model name
and rule or prompt version. When a record
changes, the new content and passages become current and the old ones are
kept with `is_current = false`.

## Language models

| Setting | Meaning |
|---|---|
| `ANALYSIS_LLM_PROVIDER` | `none` (default), `anthropic`, `openai-compatible` |
| `ANALYSIS_LLM_MODEL` | model id, required with a provider |
| `ANALYSIS_LLM_API_KEY` | secret; required for `anthropic`, optional for `openai-compatible` |
| `ANALYSIS_LLM_BASE_URL` | required for `openai-compatible` (e.g. a local server's `/v1`), optional for `anthropic` |
| `ANALYSIS_LLM_TIMEOUT_SECONDS`, `ANALYSIS_LLM_MAX_OUTPUT_TOKENS` | bounds per request |
| `ANALYSIS_LLM_SUMMARIES` | use the model for summaries (default `false`) |
| `ANALYSIS_LLM_EXTRACTION` | use the model in the interpretation stage (default `false`) |
| `ANALYSIS_LLM_ANALYST` | let the model write AI analyst answers (default `false`; [ai-analyst.md](ai-analyst.md)) |
| `ANALYSIS_LLM_TRANSLATE` | let the model translate non-English text into English (default `false`; [multilingual.md](multilingual.md)) |

Calls are plain HTTPS through `httpx2` with one retry on 429/5xx, a 2 MB
response cap, and error messages that carry only the status and error type.
Refusals and truncated answers are treated as failures. Prompts put source
text only inside `<passage>` elements with `<` and `>` replaced, flag
passages that read like instructions, and tell the model to treat passages as
data, cite only given passage ids, and say when evidence is insufficient.

## Admin API

Set `ADMIN_API_TOKEN` (32+ characters) and send `Authorization: Bearer <token>`.
Without a token configured the endpoints answer 404; with a wrong token, 401.

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/admin/pipeline` | Health: `stalled` (a due job has waited too long), `degraded` (failures in the last hour or any dead job), `idle` (no jobs) or `ok`; jobs by status; per-stage 24 h counts and mean duration; feed position; LLM provider and any configuration error |
| `GET /api/v1/admin/pipeline/jobs?status=failed&status=dead&cursor=…` | Jobs, newest first, keyset-paginated |
| `GET /api/v1/admin/pipeline/jobs/{id}` | One job with every stage run and error |
| `POST /api/v1/admin/pipeline/jobs/{id}/retry` | Retry a `failed` or `dead` job now (409 otherwise) |
| `POST /api/v1/admin/pipeline/jobs/retry-dead` | Retry every dead job |

## Tests

- `tests/unit/analysis/`: text normalization, passages, each stage with
  synthetic records, the LLM providers against `httpx2.MockTransport`
  (request shape, refusal, truncation, retry, no key in errors or logs),
  JSON output validation, prompt quoting and citation checks, entity rules.
- `tests/integration/db/test_analysis_pipeline.py` (real PostGIS): the full
  pipeline from source records to summaries with provenance, no double
  processing, new jobs for changed records, superseded jobs, failure →
  backoff → dead → retry with stage reuse, model summaries with citation
  validation and fallback, and the admin API.

All test inputs are labelled `FIXTURE`/synthetic; no test calls a real model.
