# ADR 003 — Gossip parameter defaults

**Status:** accepted (Phase 4); revisit after Group B scale tests

## Context
Spec §5.3 and §14 require gossip rebroadcast probability and counter-based
suppression to be *tunable* (not hardcoded). We need sensible defaults.

## Decision
Defaults in `GossipConfig`:
- `rebroadcast_probability = 0.7`
- `suppression_counter = 3` (don't rebroadcast after hearing 3 copies)
- `initial_ttl = 16` hops

Rationale:
- 0.7 is high enough to keep delivery near 100% in dense topologies but
  low enough to thin out duplicate traffic. Standard gossip protocols
  (Eugster et al., 2004) sit in 0.5–0.8 for these conditions.
- Counter k=3 keeps rebroadcasts O(N) instead of O(N × degree).
- TTL=16 covers a stadium-scale topology (worst case ~10 hops at 50m range,
  150m wide stadium) with margin.

## Tuning
Every scenario YAML may override any field of `GossipConfig`. If Phase 12
shows delivery dropping below 95% at scale, raise `suppression_counter`
first; if duplicate rate is excessive, lower `rebroadcast_probability`.

## Alternatives
Plumtree (push-pull hybrid) and counter-only suppression were considered.
Counter-only is simpler but starves under symmetric topologies; full
Plumtree adds state (lazy-push set) we don't yet need.
