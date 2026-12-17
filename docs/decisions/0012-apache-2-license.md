# ADR-0012: License under Apache-2.0

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** WorldNexus maintainers

## Context

WorldNexus is open source and intends to welcome individual and corporate
contributors and downstream users, including commercial ones.

## Decision

License the project under the **Apache License 2.0**. The full text is in
`LICENSE`; attribution notices go in `NOTICE`. Contributions are accepted under
the same license (inbound = outbound), with a Developer Certificate of Origin
sign-off (`git commit -s`) as described in CONTRIBUTING.md.

Third-party **data** is not covered by the code license. Each source keeps its
own terms, recorded in `docs/data-sources/`.

## Consequences

- Permissive, with an explicit patent grant and patent-retaliation clause,
  which matters for corporate adopters.
- Compatible with GPLv3 consumers (not GPLv2-only).
- Dependencies must have Apache-2.0-compatible licenses; checked in review and
  later in CI.

## Alternatives considered

- **MIT:** simpler, but no explicit patent grant.
- **AGPL-3.0:** protects against closed SaaS forks, but deters many adopters
  and contributors.
