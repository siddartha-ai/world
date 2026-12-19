# ADR-0031: Global Impact Graph

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

The project owner asked for a Global Impact Graph showing "how a reported event
may relate to countries, companies, infrastructure, industries and other
events": an interactive graph of event, entity, country and industry nodes;
relationship edges with type filters; an evidence panel; confidence
indicators; expand and collapse; search within the graph; navigation to the
original events. "Do not automatically claim that a disruption caused a market
movement. Distinguish direct evidence, inferred relationships and hypothetical
connections. Use graph visualization libraries compatible with React. Optimize
large graphs using progressive loading. Create a backend graph query service
and integration tests."

What is already stored: events placed in countries by enrichment (ADR-0021);
entities extracted from each record's current content, with type, character
span, confidence, method and an uncertainty flag (ADR-0024/0025; types include
organization, company, location and industry); relationship-stage links
between reports (same incident, shared actor, co-located; ADR-0024);
cross-category correlations with labels, confidence, explanations, quoted
attributions and supporting records (ADR-0028). The correlation view
(ADR-0028) draws only event-to-event edges in a hand-written SVG.

## Decision

1. **A read-only graph query service in `analysis`**
   (`analysis/impact_graph.py`, `analysis/impact_router.py`; queries in
   `ImpactRepository`). No new table or migration: the graph is assembled at
   read time from the stores above. Events, geo and sources are read through
   their public functions (new: an `offset` on `events.country_events`).
2. **Nodes** have stable ids: `event:<uuid>`, `country:<alpha-2>`,
   `industry:<name>` and `entity:<organization|company|location>:<name>` (names
   lower-cased). Persons and dates are not graph nodes.
3. **Edges and their evidence class:**

   | Edge | Source | Class |
   |---|---|---|
   | `located_in` (event → country) | enrichment placement | direct |
   | `mentions` (event → entity or industry) | an extracted mention in the event's record, quoted from the text | direct, or inferred when every mention is flagged uncertain |
   | correlation (driver → exposed event) | ADR-0028 label | directly documented → direct; strongly supported and potential association → inferred; hypothesis → hypothetical |
   | relationship-stage link | ADR-0024 rule | inferred |

   Every edge carries its explanation, confidence where there is one, the
   quoted text it rests on where there is one, and up to three source
   attributions. Only a quoted source can make an event-to-event edge direct;
   no edge states that one event caused another on its own.
4. **Progressive loading.** `GET /api/v1/analysis/impact-graph/node?id=` returns
   one node and its neighbours. An event's neighbourhood is bounded (25
   correlations, 15 links, 25 mentions, its countries). A country, entity or
   industry returns a page of its events in a window (default 90 days, 15 per
   page, at most 50) with `next_cursor` (an offset, capped at 500).
   `GET /api/v1/analysis/impact-graph/seeds` lists recent events with the most
   active correlations as starting points.
5. **Frontend graph library: React Flow (`@xyflow/react` 13, MIT).** It is a
   React component library with pan and zoom, a minimap, keyboard-focusable
   nodes and edges with ARIA labels, custom React node and edge components and
   viewport culling (`onlyRenderVisibleElements`). The page lays nodes out
   itself (rings around the expanded node, facing away from its parent, never
   moving once placed), so no layout engine is added. Its CSS variables are
   mapped to design tokens; edge colours use token variables because the
   library's stylesheet outranks utility classes on its own elements.
6. **Client graph state** remembers which expansion added each node, so
   collapsing removes exactly that branch. The graph holds at most 200 nodes
   and says when neighbours were left out. Search and filters (evidence class,
   relationship group) run over the loaded graph. A list view shows the same
   relationships as a table, as the non-graphical alternative.

## Consequences

- One new runtime dependency in the web app (`@xyflow/react`, with `zustand`,
  `classcat` and `@xyflow/system`), loaded only on the Impact Graph page
  (its chunk is about 93 kB gzipped with the page code).
- No graph database. Entity and industry expansion scans up to 500 records by a
  case-insensitive name match; if this becomes slow, an expression index on
  `lower(normalized)` is the next step.
- Entities are only as good as extraction: names are not resolved to canonical
  organizations (no Wikidata linking yet), so spelling variants are separate
  nodes.
- Offset paging can skip or repeat an event if new events arrive between pages;
  acceptable for exploration, and the window keeps pages stable in practice.

## Alternatives considered

- **Extending the ADR-0028 SVG view**: no pan/zoom, minimap or culling, and
  the prompt asks for a graph library.
- **Cytoscape.js or Sigma.js**: canvas/WebGL rendering is faster for very large
  graphs but not React components, and nodes are not focusable DOM elements,
  which hurts keyboard and screen-reader access.
- **A force-directed layout (d3-force, ELK)**: nodes would move on every
  expansion, which makes a progressively loaded graph hard to follow, and it
  is another dependency.
- **Stored graph edges for entities and countries**: duplicates data that is
  already indexed and would need its own invalidation.
