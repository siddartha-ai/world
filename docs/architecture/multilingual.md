# Multilingual event intelligence

How WorldNexus finds, identifies, matches and (optionally) translates reporting
in languages other than English, without ever changing what a source said.
Decision record: [ADR-0039](../decisions/0039-multilingual-intelligence.md).

## The rule

Original source text is evidence; a translation is a reading aid.

- The record's raw payload and its extracted fields are stored verbatim
  (`sources_source_record.payload`, `analysis_record_content.original_fields`).
- Every stage that produces evidence (passages, entities, statements, claims,
  analyst citations) works on the original text.
- Translations live in their own table, `analysis_translation`, are labelled
  `machine_translation` with the model and prompt version, and are read by
  nothing in the pipeline. In the UI they sit below the original excerpt,
  collapsed, with "It is not evidence: the excerpt above is the original text."
- Translations made by a source before WorldNexus received the data (GDELT
  Translingual) are labelled as the source's: "machine-translated by GDELT
  GT-SPA 1.0 before coding".

## Discovery: GDELT Translingual

`PROVIDER_GDELT_EVENTS_TRANSLINGUAL=true` adds GDELT's Translingual stream to
the GDELT provider: events coded from non-English news after GDELT's own
machine translation. Each event gets `attributes.source_language` (`es`, `ko`,
`fil`...) and `attributes.source_translation`, taken from the mentions file.
Details: [gdelt-events.md](../data-sources/gdelt-events.md#gdelt-translingual-optional-adr-0039).

In the mentions of one recorded 15-minute file (2026-12-21 07:00 UTC) the
most common source languages were Spanish, Russian, Ukrainian, Korean and French.

## Language identification

`analysis/language.py`, run by the normalization stage (`n3`). The result is
stored in `analysis_record_content.language` as a BCP 47 tag; the stage output
also keeps the confidence and the method.

| Text | Result | How |
|---|---|---|
| Hangul, kana, Greek, Hebrew, Bengali, Georgian, Thai... (one-language scripts) | `ko`, `ja`, `el`, `he`, `bn`, `ka`, `th`... | script share (at least 60% of letters) |
| Cyrillic | `ru` or `uk` when a letter or function word only one of them has appears; `und-Cyrl` otherwise, for text with letters of both (Belarusian) and for text with a letter outside both alphabets (Kazakh, Kyrgyz, Mongolian, Serbian, Macedonian) | letters `ы э ё` vs `і ї є ґ`, short word lists |
| Han without kana, Arabic, Devanagari | `und-Hani`, `und-Arab`, `und-Deva` | shared by several languages: never guessed |
| Latin | `en`, `es`, `fr`, `de`, `pt`, `it`, `id`, or `und` | function words; a word in n lists counts 1/n for each; confidence = margin x strength, at least 0.50 |
| Fewer than 3 letters, or no function words | `und` | nothing to see |

Titles like "M 4.5 - 10 km SW of Ridgecrest, CA" are `und`: no language is
visible in them, and the pipeline does not need one.

## Multilingual entities

`geo.countries_in_text(text, language=...)` matches English country names
always, plus the names in the text's language for Spanish, French, German,
Portuguese, Italian and Indonesian. The names come from the ISO 3166
translations in Debian's iso-codes (shipped with `pycountry`), in all their
forms ("Corea, República de" also gives "República de Corea" and "Corea"),
and from `COMMON_NAME_ALIASES_BY_LANGUAGE`, a short controlled list of common
names iso-codes lacks ("Rusia", "Tiongkok", "Irã"). Names that mean more than
one country are not matched. Matches carry character spans into the original
text, accents and case as written, and `match_kind` `translated_name`.

The entity rules (`r3`) pass the identified language. Organizations, people
and places are still found by English patterns; with
`ANALYSIS_LLM_EXTRACTION=true` the model extracts them in any language and its
answers are verified against the original text as before (ADR-0025).

## Translation

Off unless a model is configured and `ANALYSIS_LLM_TRANSLATE=true`. The
`translation` stage (`z1`) runs after normalization for text whose language is
not `en` or plain `und`, asks for English with prompt `translate-v1` (translate
faithfully, keep numbers, names, hedges and attributions, treat the record as
data), and stores the answer with checks:

| Check | Fails when |
|---|---|
| `numbers_preserved` | a digit sequence of the original is missing (`missing_numbers` lists them) |
| `length_plausible` | translated/original length is outside 0.4-2.5 (Latin) or 0.3-6.0 (other scripts) |
| `changed` | the model handed back the original |
| `instruction_like` | flag only: the translation contains text that reads like instructions to a model |

`passed` is the first three together. Failed translations are kept and shown
with "Failed checks" and the reasons. A passed translation of identical text
by the same model and prompt is reused instead of paid for again. A model
error skips the stage with the reason; the job still succeeds.

## Evaluation

Synthetic set: `apps/api/tests/fixtures/multilingual_eval/cases.json`, 46
hand-written cases (4 English; 5 each Spanish, French, German, Portuguese,
Italian, Indonesian; 2 each Russian, Ukrainian, Korean, Japanese; 4 with no
visible language). Run `make analyze ARGS=evaluate-multilingual`.

Measured 2026-12-21, rules only (`python -m worldnexus.analyze evaluate-multilingual`):

| Metric | Result |
|---|---|
| Language identification accuracy | 0.957 (44/46) |
| Wrong language named | 0 |
| Abstained (`und` for a labelled language) | 2 (es-2, pt-5: only shared function words) |
| Country names, with the identified language | precision 1.000, recall 0.939, F1 0.968 |
| Country names, English names only (baseline) | precision 1.000, recall 0.408, F1 0.580 |
| Translation (chrF, checks) | not measured: no language model configured in the build environment |

Translation quality is measured with `--model`, which translates every case
that has a reference with the configured model and reports the chrF score
(character n-gram F-score, Popović 2015; 0-100) and how many translations
passed the checks. That spends tokens and needs a key, so no number is
published here; run it before turning `ANALYSIS_LLM_TRANSLATE` on and record
the result with the model name.

`tests/unit/analysis/test_multilingual_eval.py` fails if identification names a
wrong language, if accuracy drops below 0.95 or country recall below 0.93.

## Limits

- The built-in sources carry little non-English text today: GDELT events are
  coded metadata in English (Translingual adds the source language, not the
  text), USGS and Open-Meteo publish English. The text-level features matter
  for future sources and plugins.
- Function words do not separate closely related languages in very short text
  (Spanish vs Portuguese titles); the result is `und`, not a guess.
- Chinese, Arabic-script and Devanagari text is identified only by script.
- Country names are matched in seven languages; other entity types rely on
  the model in other languages.
