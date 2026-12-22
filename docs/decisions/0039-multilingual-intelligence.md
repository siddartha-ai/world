# ADR-0039: Multilingual event intelligence

- **Status:** Accepted
- **Date:** 2026-12-21
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

Playbook Prompt 32 asked for multilingual news discovery, language
identification, translation and multilingual entity extraction, starting with
English and selected additional languages, with original source text
preserved, translated content distinguished from original reporting, measured
translation and entity quality, and no silent translation or alteration of
source evidence.

What existed: the normalization stage stored a crude `en`/`und` guess; entity
rules and country matching worked on English names only; all GDELT events come
from GDELT's English-language stream; nothing translated anything.

## Decision

1. **Discovery: GDELT Translingual.** The GDELT provider can also read GDELT's
   Translingual stream (`PROVIDER_GDELT_EVENTS_TRANSLINGUAL`, off by default):
   events GDELT coded from news in other languages after translating them with
   its own engine. The matching mentions file names each source article's
   language (`MentionDocTranslationInfo`); it is added to the raw payload and
   becomes `attributes.source_language` and `attributes.source_translation`.
   The event description and the event page say the event was coded from a
   machine-translated article; the original article stays the evidence link.
   Same source, same terms, no new host.
2. **Language identification** (`analysis/language.py`, normalization stage
   `n2`) without a model or a new dependency: a script that belongs to one
   language names it (Hangul, kana, Greek, Hebrew, Bengali...); Latin text is
   scored against short function-word lists for the supported languages,
   words shared between lists counting in part; Cyrillic is split into Russian
   and Ukrainian only by letters or words one of them lacks. Everything else is
   `und` or `und-<Script>`. The tag is a BCP 47 code. It never guesses: short
   text without signal is `und`.
3. **Supported languages:** English plus Spanish, French, German, Portuguese,
   Italian and Indonesian for identification and country names; Russian,
   Ukrainian, Korean, Japanese, Greek, Hebrew and other single-language scripts
   for identification only.
4. **Multilingual entities:** `geo.countries_in_text(text, language=...)` also
   matches country names in the text's language, from the ISO 3166 translations
   that ship with `pycountry` (iso-codes) plus a few common short names per
   language, and now returns character spans into the original text. Entity
   rules `r3` pass the identified language. Other entity types stay
   English-pattern rules; the model path (ADR-0025) handles any language.
5. **Translation is optional, labelled and separate.** A new `translation`
   stage (`z1`, prompt `translate-v1`) asks the configured model for an English
   translation only when `ANALYSIS_LLM_TRANSLATE=true` and the text is not
   English. The result goes to a new table, `analysis_translation`
   (migration 0014), with the model, prompt version, the identified and
   model-reported languages, and reference-free checks (every number kept,
   plausible length, text actually changed, instruction-like text flagged).
   Failed translations are kept with `passed=false`. No later stage reads
   translations: classification, entities, passages, claims and citations all
   work on the original text, so a translation cannot change what a source
   said. A passed translation of identical text is reused on re-runs.
6. **API and web:** `GET /analysis/events/{id}/evidence` adds `records`: the
   identified language of each cited record and its translations, labelled
   `machine_translation`. `GET /events/{id}` adds `original_language` from the
   source. The evidence panel marks excerpts with their language (`lang`
   attribute), says "Original in Spanish", and shows translations collapsed,
   labelled with the model and a warning when checks failed.
7. **Evaluation:** a 46-case synthetic set (`tests/fixtures/multilingual_eval`)
   and `make analyze ARGS=evaluate-multilingual [--model]` report
   language-identification accuracy (with abstentions and wrong tags apart),
   country precision/recall against an English-names-only baseline, and, with a
   model, chrF against reference translations and the check pass rate.

## Consequences

- Non-English reporting can enter through GDELT Translingual with its
  language visible, and records in other languages are tagged, matched to
  countries in their own language and, if the operator pays for it, translated
  with the translation clearly labelled.
- No new runtime dependency, process or service; one new table.
- Amended 2026-12-22 (`n3`): Cyrillic text is named Russian or Ukrainian only
  when no other Cyrillic language fits; Bulgarian, Belarusian, Kyrgyz,
  Macedonian and Mongolian were mislabelled before and are now `und-Cyrl`.
- The pipeline version changes (`n2`, `z1`, rules `r3`), so stored records
  are re-analysed once. Translation then costs one model request per
  non-English record when enabled, minus reused translations.
- The built-in sources carry little non-English text today (GDELT rows are
  coded metadata in English; USGS and Open-Meteo are English), so the
  text-level features mainly serve future sources and plugins.
- Function-word identification is weak on very short text and on closely
  related languages; it abstains rather than guess, which the evaluation
  measures.

## Alternatives considered

- **A language-identification library (fastText lid.176, CLD3, langdetect).**
  Better on short text, but a model file or native dependency, and they always
  answer, which hides uncertainty. Can be added later behind the same function.
- **Translating everything into English before analysis.** Simpler downstream
  rules, but evidence would then be the model's words, not the source's; rejected.
- **GDELT's DOC API in other languages.** Article lists without locations or
  event types (ADR-0020's reasoning), so no.
- **A translation service API (DeepL, Google).** Another key, another data
  processor and terms to review; the configured model provider already exists.
