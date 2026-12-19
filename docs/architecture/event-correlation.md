# Event correlation and knowledge graph

| | |
|---|---|
| Status | **Implemented** ([ADR-0028](../decisions/0028-event-correlation-and-knowledge-graph.md), migration `0010`) |
| Code | `apps/api/src/worldnexus/modules/analysis/correlation.py` (rules), `correlation_service.py` (candidates, storage, re-evaluation, graph read), `stages/correlation.py`, `correlation_router.py`; web `apps/web/src/features/correlations/` |
| Tests | `tests/unit/analysis/test_correlation.py` (evaluation set and edge cases), `tests/integration/db/test_analysis_pipeline.py` (stage, API, re-evaluation), `apps/web/src/features/correlations/*.test.ts(x)` |

The engine finds relationships between events of **different kinds**: a hazard
and the infrastructure near it, a supply disruption and a market report on the
same commodity, a vulnerability and the software it touches, a trade
restriction and the industry it names. Same-incident reports, shared actors
and co-located events stay with the relationship stage
([intelligence-pipeline.md](intelligence-pipeline.md)).

## Rules (version r1)

An arrow runs from the **driver** to the **exposed** event. The exposed event
may be reported up to the lag before the driver (clocks and reporting delays
differ) and must occur within the window after it, measured from the driver's
end when it has one.

| Relation type | Driver | Exposed | Window | Needs |
|---|---|---|---|---|
| `infrastructure_disruption` | natural-disaster, weather | infrastructure; energy power-outage, fuel-supply-disruption, energy-facility-incident, nuclear-incident; aviation airport-disruption, airspace-restriction; maritime port-disruption, shipping-route-disruption; technology service-outage | −6 h to +7 d | both points within 150 km (400 km for cyclones, winter storms, tsunamis, droughts, heat, cold, heavy rain, floods), or a shared country when one has no precise point |
| `commodity_exposure` | energy energy-facility-incident, fuel-supply-disruption, nuclear-incident; maritime shipping-route-disruption, port-disruption, piracy | finance market-movement, economic-indicator | −6 h to +7 d | the same commodity in both reports |
| `software_ecosystem_exposure` | cybersecurity vulnerability, malware, ransomware | technology service-outage; cybersecurity data-breach, ransomware, malware | −1 d to +30 d | the same CVE, company or organization (or industry, as a hypothesis) |
| `industry_exposure` | geopolitics sanctions; technology tech-regulation | finance, energy, maritime, aviation; technology service-outage, product-launch | −1 d to +30 d | a shared company, or a shared country with a shared industry |

## Labels

| Label | When | Confidence | Re-evaluated after |
|---|---|---|---|
| Directly documented | a report on the exposed event attributes it to the driver ("due to the flooding", "knocked out by the storm", "citing the sanctions"), quoted; or both cyber reports name the same CVE | 0.85–0.95 | 30 days |
| Strongly supported association | time, place and category fit, plus a shared company, location, commodity or country, or the exposed report names the hazard | 0.65–0.80 | 14 days |
| Potential association | time, place and category fit only | 0.45–0.60 | 7 days |
| Hypothesis | a weak signal: country-level overlap, a shared industry | 0.20–0.35 | 3 days |

Never a correlation: timing alone; two precise points beyond the radius (even
in one country); an exposed event before the driver beyond the lag; a report
that denies the link ("not caused by", "unrelated to"); reports of one
incident; a shared country alone; retracted events. Explanations use causal
words only for a documented link, and then as the source's statement.

## Flow

1. The `correlation` stage (r1, after `verification`) takes each event the
   record feeds and finds candidates: events of the other side's categories
   in the rule's window (in the event's countries for place-based rules),
   events near its point, events naming the same organizations, and every
   event it is already correlated with. Each query returns at most 50 events,
   newest first.
2. It loads the current normalized text and extracted entities (organization,
   company, location, industry) of every candidate's records, runs every rule
   in both directions, keeps the strongest 25 per event and upserts them.
3. Stored correlations of the event that were not found again are switched off
   (`is_active = false`) with the reason; a retracted event switches off all of
   its correlations. Nothing is deleted.
4. `make analyze ARGS=correlations` (`--limit N`, default 200) re-evaluates
   active correlations past `expires_at`: refreshed, relabelled or switched off.

## API

`GET /api/v1/analysis/events/{event_id}/correlations?depth=1&include_stale=false`

- `nodes`: the event (depth 0) and correlated events (depth 1, or 2 with
  `depth=2`), at most 40; `truncated` says when the limit was hit.
- `edges`: driver → exposed, with `relation_type`, `label`, `confidence`,
  `explanation`, typed `evidence` (lag, distance, proximity basis, shared
  countries, entities, locations, industries, terms, hazard words, the quoted
  sentence and its record), `supporting_record_ids`, `rule_version`,
  `evaluated_at`, `expires_at`, `expired`, `is_active`, `inactive_reason`.
- Expired and switched-off correlations only with `include_stale=true`.
- 404 `event_not_found` for an unknown event.

## Knowledge graph view

`features/correlations` draws the event in the middle and its correlated
events on rings, as SVG (no graph library). Each label has its own line
pattern (solid, long dash, short dash, dotted) as well as a colour, with a
legend. Nodes are keyboard-reachable buttons; selecting one lists its
correlations with explanations and evidence, and can re-centre the graph on
it. A list view carries the same data. It opens as **Related events** next to
**Evidence** on analyst sources.

## Evaluation

`tests/fixtures/correlation_eval/cases.json`: 25 SYNTHETIC pairs (13 expected
correlations covering every relation type and label, 12 false-positive traps).
`pytest tests/unit/analysis/test_correlation.py` requires zero false positives
and every expected type and label. Result at r1: 13 of 13 expected found with
the right label, 0 of 12 traps correlated. The set measures the rules against
cases written for them; it is not a measure of recall on real feeds.

## Limits

- Bounded candidate queries can miss older candidates on a busy day; a pair is
  only evaluated when one of its events is processed or re-evaluated.
- Attribution and commodity detection are English patterns.
- No model proposes correlations.
- Entity, country and industry nodes and a graph library are later work (the
  impact graph); it can read `analysis_event_correlation`.
