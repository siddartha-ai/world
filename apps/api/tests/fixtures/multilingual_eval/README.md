# Multilingual evaluation set (synthetic)

`cases.json` is a **synthetic** evaluation set for language identification,
country-name extraction in the selected languages and machine translation
(ADR-0039). Every text was written by hand for this project and starts with
`FIXTURE:`; the towns and organisations in it are fictional (country names are
real, because country recognition is what is measured). Nothing in it describes
a real event, and it must never be shown as data. It is licensed with the
repository (Apache-2.0).

Each case has labels written from the text alone:

- `language`: the BCP 47 tag of the text, or `und` when nothing in the text
  shows its language (a row of proper nouns, Chinese characters without kana,
  Arabic script). Answering `und-Hani` or `und-Arab` for an `und` case is correct.
- `countries`: ISO 3166-1 alpha-2 codes of countries the text names, in any language.
- `reference_en`: a reference English translation, or `null` for English and
  no-signal cases.
- `tags`: `no_signal`, `ambiguous_script`, `demonym` mark the hard cases.

Run it with `make analyze ARGS=evaluate-multilingual` (rules) or
`make analyze ARGS="evaluate-multilingual --model"` (also translates every case
with the configured model, which spends tokens). Results and how they are
measured: [docs/architecture/multilingual.md](../../../../../docs/architecture/multilingual.md).
