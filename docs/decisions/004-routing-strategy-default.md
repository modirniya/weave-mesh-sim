# ADR 004 — Default unicast routing strategy

**Status:** accepted (Phase 7); may change after Group D adversarial tests

## Context
Spec §5.4 requires at least two interchangeable unicast strategies:
epidemic (flooding) and gradient. We need to pick a default.

## Decision
**Default: `EpidemicRouter`** (flooding via the same gossip suppression).

Rationale:
- Epidemic always works given a connected component. Gradient depends on
  having seen the recipient before — for many real-world first-contact
  unicasts (e.g., reply to a stranger), the gradient table is empty.
- Epidemic has a higher bandwidth cost, but the protocol's gossip dedup
  + counter suppression already cap it.
- Gradient is preferred when the recipient is well-known (frequent peer)
  and bandwidth matters. Phase 12+ scenarios opt into `GradientRouter`
  explicitly via NodeConfig.

## Consequences
+ Lowest surprise: an addressed unicast always reaches the recipient if a
  multi-hop path exists.
- Higher bandwidth than gradient under steady-state traffic. Mitigated by
  gossip dedup + suppression counter.

## Alternatives
Gradient-with-flood-fallback was considered as default. Rejected because
it pessimises bandwidth in the early life of a node (no observations yet)
without adding correctness. Operators can switch by passing
`NodeConfig(router=GradientRouter())`.
