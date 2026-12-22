# Intelligence briefings

| | |
|---|---|
| Status | **Implemented** |
| Code | `apps/api/src/worldnexus/modules/analysis/briefing.py`, `briefing_router.py`; `apps/web/src/features/overview/briefings-panel.tsx` |
| Endpoint | `GET /api/v1/analysis/briefing` |
| UI | Global Overview, right rail |

A briefing answers "what should I look at first in this period?" from stored
rows only. It calls no language model, computes no score and predicts nothing.

## Request

The filters of the events endpoints: `category`, `country`, `severity`
(repeatable), `start`, `end` (default: the last 24 hours), `bbox`, and `limit`
(1 to 20, default 5). The dashboard sends the filters it shows, so the
briefing always matches the globe.

## Answer

| Field | Meaning |
|---|---|
| `overview[]` | sentences restating the window's counts (the same counts as `/events/stats`) |
| `events[]` | notable events, one per group of reports |
| `events[].reason` | the stored facts that decided the position, e.g. "Severity severe, 3 reports" |
| `events[].summary` | the summary the pipeline stored ([intelligence-pipeline.md](intelligence-pipeline.md)), with `producer` `rule` or `ai` (only when `ANALYSIS_LLM_SUMMARIES` is on); null until the event is processed |
| `events[].sources[]` | up to three source records: name, link, attribution, licence, times |
| `findings[]` | observations by enabled plugins' briefing tools, each with the plugin, tool and the events it rests on ([plugins](../plugins/README.md)); empty without one |
| `method`, `limitations[]` | how events were ordered and what that does not mean; the panel shows both |

## Order

1. Severity: extreme, severe, moderate, minor, then unknown.
2. Reports deduplication grouped as the same event, most first.
3. Time, newest first.

Retracted events are left out, and a group of reports appears once.

## Limits

- Many news events have no stated severity, so a well-measured minor
  earthquake ranks above a widely reported news event. Filter by category to
  brief on one topic.
- The number of reports shows attention, not truth; independent confirmation
  is judged per claim in the evidence panel
  ([evidence-verification.md](evidence-verification.md)).
- Briefings are made on request. They are not scheduled, stored or sent.
