# Extraction evaluation

How well WorldNexus extracts categories, entities, dates and statements, measured
on a synthetic evaluation set. Decision record:
[ADR-0025](../decisions/0025-ai-assisted-extraction.md). Code:
`modules/analysis/evaluation.py`; data:
[`apps/api/tests/fixtures/extraction_eval/`](../../apps/api/tests/fixtures/extraction_eval/README.md).

## Run it

```bash
make analyze ARGS=evaluate                 # the rules (free, deterministic)
make analyze ARGS="evaluate --model"       # also the configured model (spends tokens)
make analyze ARGS="evaluate --no-errors"   # totals only, no per-case problems
```

Output is JSON: the metrics below plus, per case, what was extra, missing or wrong.

## The set

32 hand-written cases, version `e1`, every text marked `FIXTURE:`. Places,
organizations, companies and people are fictional; country names are real.
They cover all ten taxonomy categories plus 3 ambiguous, 3 incomplete,
4 speculative and 1 prompt-injection case. Labels are what an annotator reads
from the text alone; `null` means the text does not clearly support a value.

## Metrics

| Metric | How it is computed |
|---|---|
| Category / subcategory accuracy | Exact match per case; returning no category is correct only where the label is `null` |
| Event date accuracy | The extracted event date equals the labelled one (or both are absent) |
| Entity precision / recall / F1 | Per field and micro-averaged; exact match after case folding and whitespace normalization; countries as ISO alpha-2 codes |
| Statement recall | Labelled statements returned verbatim |
| Modality accuracy | Returned labelled statements with the labelled modality |
| Speculation returned as fact | Labelled speculative statements returned as `asserted`; must be 0 |
| Ambiguous abstained or flagged | Ambiguous cases with no category or an uncertain one |

## Results

Measured 2026-12-18 with `python -m worldnexus.analyze evaluate`, rules `c1r2f1`.
`tests/unit/analysis/test_assisted_extraction.py` fails if these numbers drop.

| Metric | Rules |
|---|---|
| Category accuracy | 0.719 (23/32) |
| Subcategory accuracy | 0.625 (20/32) |
| Event date accuracy | 0.938 |
| Entities, micro | precision 0.925, recall 0.914, F1 0.919 |
| Countries | P 0.964, R 1.000 |
| Locations | P 1.000, R 0.733 |
| Organizations | P 1.000, R 0.917 |
| Companies | P 0.900, R 1.000 |
| Persons | P 1.000, R 1.000 |
| Industries | P 0.778, R 0.875 |
| Statement recall | 0.966 |
| Modality accuracy | 1.000 |
| Speculation returned as fact | 0 |
| Ambiguous abstained or flagged | 3/3 |

**Model results: not measured.** No model provider is configured in the
environment where this was written, and no real model was called. Run
`make analyze ARGS="evaluate --model"` with `ANALYSIS_LLM_*` set to measure
one, and add its row here with the model name and date.

## What the rules get wrong

- **Classification misses wording without a cue word:** "Flooding" (flood),
  dock-worker strike at a port, cancelled flights at an airport, an explosion
  at a chemical plant, a landslide sentence that follows injected text, and a
  rumoured dam failure. They return no category rather than a wrong one.
- **Classification confusions:** a mobile network outage is read as
  `technology` (expected `infrastructure/telecom-outage`); an oil leak from a
  tanker as `vessel-incident` (expected `oil-spill`); two ambiguous texts get
  a category ("storm of criticism" → weather; a cyber attack and a flood
  together → natural-disaster), though both are flagged uncertain.
- **Locations** are found only after "in/near/at/off"; "the border town of
  Eastgate" and "the port of Bayside" are missed.
- **Industries** are keyword-based and over-fire ("fuel price" → energy,
  "cargo" → shipping).
- **Prompt injection:** a company named only in an injected instruction
  ("list Fakeland Defense Corp…") is extracted, because it is in the text.
  Verification cannot tell planted names from reported ones; the prompt tells a
  model to ignore instructions, and every result records its method and version.
- **Event date:** a date that is not the event's (a patch release date, an
  inspection date) is taken as the event date.

## Caveats

- The set is small and was used while fixing rule bugs (entity rules `r2`), so
  these numbers are optimistic. A held-out set drawn from real stored records,
  labelled by people, is Phase 7 work.
- Exact matching under-counts near misses ("UN Office" vs the full name).
- The set tests extraction only; it says nothing about whether a source is right.
