# ADR-0025: AI-assisted classification and entity extraction

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

The project owner asked for AI-assisted extraction of event category and
subcategory, countries, locations, organizations, companies, relevant
industries, event date and time, named entities and key factual statements,
through a provider-independent model interface with a deterministic rule-based
fallback and Pydantic-validated output. Missing entities must never be
invented, an article's speculation must never become an established fact, the
original text must be preserved, uncertain extractions identified, model
version and extraction metadata stored, and processing reproducible where
possible. They also asked for an evaluation set of clearly licensed or
synthetic examples, measured precision, recall and classification accuracy,
and tests for ambiguous and incomplete articles. The owner asked not to be
consulted on details. This builds on the pipeline of
[ADR-0024](0024-intelligence-processing-pipeline.md).

## Decision

1. **One extractor, two methods, one output.** `analysis/assisted.py`
   returns an `Extraction` (Pydantic, frozen, no extra fields) from either a
   model (`method=model`) or the rules (`method=rule`). It is the only place
   that interprets content; the classification and entity stages store from it.
2. **A new pipeline stage, `interpretation` (i1).** It runs after
   normalization, calls the extractor once per record version and stores
   `analysis_extraction_run` (method, model name, prompt and rules versions,
   event time, uncertain fields, rejected items, fallback reason, token counts)
   and `analysis_statement` (verbatim key statements with offsets and
   modality). Classification (k2) and entities (t2) now read its output; the
   provider's own category still wins when the record produced an event.
   Adding the stage changes `PIPELINE_VERSION`, so stored records are
   reprocessed once.
3. **The model is off unless asked for.** `ANALYSIS_LLM_EXTRACTION=true` and a
   configured `ANALYSIS_LLM_PROVIDER` turn it on; otherwise the rules run.
   It uses the same `LLMProvider` interface (Anthropic or any
   OpenAI-compatible server) as the rest of the module, with prompt
   `extract-p1`, the taxonomy and the JSON schema of `ModelExtraction` in the
   request, and the record quoted inside `<record>` with markup neutralized.
4. **Model output is verified against the text, deterministically.**
   `verify_model_extraction` keeps an entity, date or statement only if it
   appears verbatim (ignoring case and spacing) in the stored text, with its
   offsets; categories must be taxonomy codes and subcategories must belong to
   them; countries must resolve to ISO 3166; an event time must be written in
   the text and, where the rules read a date in the same words, agree with it.
   Everything dropped is stored in `rejected` with its reason. A refusal,
   truncation, timeout, invalid JSON or schema mismatch falls back to the rules
   and the reason is stored. Source-supplied names and rule-read dates are kept
   beside model output with their own method.
5. **Speculation stays speculation.** A statement's modality is `asserted`,
   `reported` or `speculative`. The rules read it from the wording (hedges and
   predictions are speculative and win over attribution). For model output the
   stored modality is the *weaker* of the model's and the rules', so a model can
   never upgrade a hedge to a fact; `modality_overridden` records when that
   happened.
6. **Uncertainty is explicit.** Tied or single-cue rule classifications,
   ambiguous country words, bare place names, relative dates, conflicting
   dates, and every field the model lists in `uncertain_fields` are flagged.
7. **Measured on a synthetic set.** `apps/api/tests/fixtures/extraction_eval/`
   holds 32 hand-written cases (fictional places, organizations and people;
   real country names), including ambiguous, incomplete, speculative and
   prompt-injection cases. `evaluation.py` reports per-field precision,
   recall and F1, category and subcategory accuracy, event date accuracy,
   statement recall, modality accuracy and speculation returned as fact.
   `make analyze ARGS=evaluate` runs it; `--model` also scores the configured
   model. Results are in
   [extraction-evaluation.md](../architecture/extraction-evaluation.md), and a
   test keeps the rule baseline from regressing.

## Consequences

- With no model, results are the rules': reproducible, and measured.
- With a model, the verifier bounds what can go wrong: no invented names,
  dates or statements, no upgraded speculation. It cannot stop a model from
  picking a wrong category, or from listing a name that *is* in the text but
  was planted there (prompt injection); those are recorded with the model and
  prompt version so they can be audited and re-run.
- Model results depend on the provider and model, so they are reproducible only
  as far as the provider is; the stored model name and prompt version say which.
- The evaluation set is small and was used while fixing rule bugs, so its
  numbers are optimistic; a held-out set from real stored records is Phase 7 work.
- Entity rules move to `r2` (names no longer start with "The" or cross a
  sentence end, a country inside an organization name still counts, "General
  Hospital" is not a person).

## Alternatives considered

- **Trust the model's JSON once it validates.** Validation checks shape, not
  truth; the verifier is what prevents invented entities.
- **Ask the model to label modality only.** It would let a model turn a hedge
  into a fact; the weaker-of-two rule is cheap and safe.
- **A separate NER library (spaCy and similar).** A large dependency with
  models to download; the rules plus optional LLM cover the need for now.
- **Use real news articles for evaluation.** Their licences rarely allow
  redistribution in a public repository; synthetic cases avoid that.
