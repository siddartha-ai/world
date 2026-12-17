# ADR-0001: Record architecture decisions

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** WorldNexus maintainers

## Context

WorldNexus is built by a small, changing group of contributors, including AI
coding assistants. Decisions made early (stack, boundaries, data rules) shape
everything after them. Without a written record, the reasons get lost and
decisions are re-argued or silently reversed.

## Decision

We keep Architecture Decision Records (ADRs) in `docs/decisions/`, using the
lightweight format in [0000-template.md](0000-template.md) (context, decision,
consequences, alternatives).

- Files are named `NNNN-kebab-case-title.md` and numbered sequentially.
- Status is one of `Proposed`, `Accepted`, `Deprecated`, `Superseded by ADR-NNNN`.
- Accepted ADRs are not edited for substance. To change a decision, write a new
  ADR that supersedes the old one and update the old one's status line.
- Any change that adds a runtime dependency, a new process, a new data store,
  or alters module boundaries needs an ADR in the same pull request.

## Consequences

- Reasons behind the architecture stay discoverable next to the code.
- Small overhead per significant change.
- The index in [README.md](README.md) must be kept current.

## Alternatives considered

- **Wiki pages:** drift from the code and are not reviewed in pull requests.
- **No formal record:** cheapest now, most expensive later.
