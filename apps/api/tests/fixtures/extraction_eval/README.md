# Extraction evaluation set (synthetic)

`cases.json` is a **synthetic** evaluation set for AI-assisted classification
and entity extraction (ADR-0025). Every text was written by hand for this
project and starts with `FIXTURE:`; the towns, organizations, companies and
people in it are fictional (country names are real, because country
recognition is what is measured). Nothing in it describes a real event, and it
must never be shown as data. It is licensed with the repository (Apache-2.0).

Each case has `expected` labels written from the text alone:

- `category` / `subcategory`: taxonomy codes, or `null` when the text does not
  clearly fit one (ambiguous or incomplete cases).
- `countries`: ISO 3166-1 alpha-2 codes of countries the text names.
- `locations`, `organizations`, `companies`, `persons`: names exactly as written.
- `industries`: WorldNexus industry labels the text is clearly about.
- `event_date`: the date the event happened (`YYYY-MM-DD`) if the text states
  it in full, else `null`.
- `statements`: sentences (verbatim) whose modality is checked; speculation
  must come back as `speculative`, never `asserted`.
- `tags`: `ambiguous`, `incomplete`, `speculative`, `injection` mark the
  hard cases.

Run it with `make analyze ARGS=evaluate` (rules) or
`make analyze ARGS="evaluate --model"` (the configured model). Results and how
they are measured: [docs/architecture/extraction-evaluation.md](../../../../../docs/architecture/extraction-evaluation.md).
