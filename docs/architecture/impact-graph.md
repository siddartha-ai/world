# Global Impact Graph

Decision: [ADR-0031](../decisions/0031-global-impact-graph.md).

The Impact Graph shows how a reported event may relate to countries,
organizations, places, industries and other events. It is built one node at a
time from what WorldNexus stores; nothing in it is estimated.

## Evidence classes

| Class | Meaning | Line |
|---|---|---|
| Direct evidence | A source states it: the report names the organization, place or industry (quoted), the event is recorded in the country, or a source attributes the link between two events (quoted). | solid |
| Inferred | Rules derived it from shared time, place, names or categories. Not a statement that one caused the other. | dashed |
| Hypothetical | A weak signal (a correlation labelled *hypothesis*). Something to check. | dotted |

Event-to-event edges are correlations (ADR-0028), drawn from the driver to the
exposed event, and relationship-stage links (ADR-0024). Line width follows
confidence.

## API

| Endpoint | Returns |
|---|---|
| `GET /api/v1/analysis/impact-graph/seeds?days=90&limit=12` | Recent events with the most active correlations. |
| `GET /api/v1/analysis/impact-graph/node?id=…&days=90&limit=15&cursor=` | `ImpactExpansion`: the node, its neighbours, the edges to them, `total_neighbors` and `next_cursor`. |

Node ids: `event:<uuid>`, `country:<alpha-2>`, `industry:<name>`,
`entity:<organization|company|location>:<name>` (names lower-cased). Invalid ids
return 422 `invalid_impact_node`; unknown events and countries 404
`impact_node_not_found`.

An event returns its whole bounded neighbourhood (its countries, up to 25
named organizations, places and industries, 25 active correlations and 15
links). A country, entity or industry returns its events in the window, newest
first, a page at a time.

## Page

`/impact-graph?node=<id>&days=90`. Without `node`, it offers the seed events and
a country picker. Event cards in country profiles link here.

- Double-click a node, or select it and press **Expand**, to load its
  neighbours; **Collapse** removes the branch it opened; **Load more** pages a
  country, entity or industry.
- Filters: evidence class and relationship group (correlations, related
  reports, organizations/places/industries, countries).
- Search highlights matching nodes in the loaded graph.
- The evidence panel shows a selected relationship's class, label, confidence,
  explanation, quote and sources, or a selected node's details with the
  evidence and correlation drawers and a link to the analyst.
- **List** shows every visible relationship as a table.
- The graph holds at most 200 nodes.

## Tests

- `apps/api/tests/integration/db/test_analysis_pipeline.py::test_impact_graph_expands_events_countries_entities_and_industries`:
  the pipeline runs on SYNTHETIC reports; seeds, an event's neighbourhood
  (correlation, country, company and industry with quotes, links), entity and
  country expansion with paging, 404 and 422.
- `apps/api/tests/unit/analysis/test_impact_graph.py`: node ids, quotes,
  cursors, evidence classes.
- `apps/web/src/features/impact-graph/*.test.ts(x)`: graph state (expand,
  collapse, filters, search, limits, layout) and the page.
