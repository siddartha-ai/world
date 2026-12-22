# Evidence and source verification

| | |
|---|---|
| Status | **Implemented** ([ADR-0027](../decisions/0027-evidence-and-source-verification.md)) |
| Code | `apps/api/src/worldnexus/modules/analysis/verification.py` (rules), `stages/verification.py` (stage), `evidence_router.py`; `apps/web/src/features/evidence/` |
| Endpoint | `GET /api/v1/analysis/events/{event_id}/evidence` |
| Tables | `analysis_claim`, `analysis_claim_evidence`, `analysis_claim_history`; `sources_source.source_type` |

The verification stage is the last stage of the intelligence pipeline
([intelligence-pipeline.md](intelligence-pipeline.md)). For every event a
record feeds, it pools the records of that event and of the reports grouped
with it, and decides from them only:

1. which **claims** the sources make,
2. which records **support**, **contradict** or only give **context** for each,
3. how many **independent origins** stand behind each side,
4. what kind of **evidence** each record is and how good it is,
5. the claim's **status**, **confidence** and the **reason**, kept in a history.

## Claims

| Basis | Comes from | Example |
|---|---|---|
| `source_reported` | values read from the sources' key statements | "Reported deaths: 12." (`deaths=12`) |
| `rule_derived` | the summaries stage's template sentences | "Classified as Natural disaster (earthquake)…" |
| `ai_inference` | a model-written summary sentence | always shown as **AI inference**, with model and prompt |

Source-reported claims cover deaths, injured, missing and displaced people,
and earthquake magnitude. Values can be exact ("12", "twelve"), bounds ("at
least 12", "up to 200"), approximate ("about 2,000", "dozens") or zero ("no
one was killed"). Magnitudes match within ±0.2.

## Evidence

For a source-reported claim, every pooled record that mentions the same
measure is evidence:

| Stance | When |
|---|---|
| `supports` | the record states the same value |
| `context` | a compatible but different value ("at least 10" for "12"), or speculative wording |
| `refutes` | an incompatible value |

Each row stores the excerpt (the deciding statement, verbatim), its modality,
the record's publication and retrieval time, a label, an origin and quality.

### Labels

| Label | Meaning |
|---|---|
| Primary source | the source publishes its own observation or measurement (`source_type = primary`) |
| Official statement | an official body speaks, as the source or quoted by name in it |
| Secondary reporting | a news outlet or aggregator reports what others observed or said |
| Unverified report | speculative wording, or a source whose type nobody reviewed; listed, never counted |
| AI inference | (a claim's basis) written by a language model from cited records |

Nothing is ever labelled verified: being stored, reachable or official does not
make a report true.

### Origins

Records are one origin when they:

- come from the same publisher (host of the record URL, or the provider when
  there is no URL);
- have near-identical text (Jaccard ≥ 0.5 on word 5-shingles; identical text
  for records under 12 words): a syndicated or copied report;
- carry the same wire report (`(Reuters)`, `(AP)`… or "Reuters reported");
- repeat the same press release or statement ("said in a statement", "press
  release") with overlapping text.

For one claim, statements attributed to the same speaker ("the Fixture Police
said") are one origin too. Each evidence row keeps the origin's note, so the
grouping can be checked.

### Quality

`high` (primary or official, dated, linked, nothing flagged), `medium`, or
`low` (unverified, or two or more flags). Flags: no publication date,
retrieved over a week after publication, no link, unverified, anonymous
attribution, copy of another report, source type unreviewed.

## Assessment

| Status | Rule |
|---|---|
| `supported` | at least two independent counted origins, or the primary source that measured it, and no counted contradiction |
| `disputed` | counted independent origins on both sides |
| `unverified` | everything else, including many copies of one report |
| `refuted` | never set automatically; reserved for a person |

Confidence: unverified 0.25 (0.10 with no counted support); supported 0.6 plus
0.1 per further origin and 0.1 for a primary source, at most 0.9; disputed
half the supporting share. The rationale says how many reports and origins
stand on each side and why; disputed counts add that counts are often revised.

A history row is written on the first assessment, on every change of status,
confidence or counts, and when a source-reported value is no longer stated by
any current record (the claim stops being current but is kept).

## API

```text
GET /api/v1/analysis/events/{event_id}/evidence
```

Returns `claims` (disputed first, then source-reported, AI, template), each
with `evidence` (stance, label, source, excerpt, dates, origin, quality,
flags) and up to 20 `history` entries; `origins` (independent origins among
cited records), `reports` (distinct records), `assessed_at`, and `records`:
each cited record's identified language with any machine translations,
labelled `machine_translation` ([multilingual.md](multilingual.md)). Excerpts
are always quoted from the original text. 404 `event_not_found` for an
unknown event.

## Frontend

`EvidencePanel` (and `EvidenceDrawer`, a button that opens it) from
`@/features/evidence`. The AI analyst page shows an **Evidence** button on
every cited source that belongs to an event. Text from sources is rendered as
text; only `http(s)` links are shown. Excerpts carry their language (`lang`
attribute, "Original in Spanish"); machine translations are shown collapsed
under the excerpt, labelled with the model, never in its place.

## Tests

- `apps/api/tests/unit/analysis/test_verification.py`: value reading, wire and
  release detection, origins (publisher, copies, provider), labels, many
  copies staying unverified, independent support, conflicts, compatible values,
  same speaker, primary sources, speculation and unreviewed sources, determinism.
- `apps/api/tests/integration/db/test_analysis_pipeline.py`: end to end on
  PostGIS with SYNTHETIC reports: three copies of one wire story (3 reports, 1
  origin, unverified); conflicting counts (both disputed, history, API); a
  primary source, a speculative unreviewed post and a retired claim.
- `apps/web/src/features/evidence/evidence-panel.test.tsx`.

## Known limits

- Only casualty counts and magnitudes are compared.
- Independence is a heuristic; reworded copies of a press release without a
  telltale phrase look independent.
- English wording only.
