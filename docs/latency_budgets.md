# Latency budgets per scenario (Path A Phase 7)

Per-scenario worst-case latency caps. Enforced by
`tests/scenarios/test_latency_budgets.py` against each scenario's
metrics report (`latency_p99_ms`).

Scenarios that don't appear here either (a) have no meaningful latency
to gate (cliff sweeps, schema tests) or (b) the existing pass criteria
already make latency assertions through other means.

| Scenario | p99 budget | Rationale |
|----------|-----------|-----------|
| 01 two_nodes_in_range | 500 ms | Single-hop direct delivery; anything slower is a regression |
| 02 linear_chain_10_nodes | 2000 ms | 10-hop chain at ~50ms median latency per hop |
| 03 star_topology | 1500 ms | Hub-mediated, two hops max |
| 04 disconnected_partitions | 500 ms | Cluster-internal only; same as scenario 01 |
| 05 single_node_broadcast | 0 ms | No deliveries; latency budget moot |
| 06 crypto_roundtrip | 500 ms | One signed broadcast |
| 07 stadium_60k_static | 30000 ms | 30s for stadium-wide; users lose interest beyond |
| 08 festival_20k | 30000 ms | Same target as stadium |
| 09 urban_protest_10k | 30000 ms | Linear topology, similar bound |
| 10 disaster_zone_5k | 5000 ms | Local cluster only; budget per partition |
| 11 halftime_flow | 30000 ms | Mobility doesn't change latency budget |
| 12 evacuation | 30000 ms | Same |
| 13 arrival_wave | 30000 ms | Same |
| 14 bridging_node | 60000 ms | Mule routing is inherently slow — minutes acceptable |
| 15 partition_recovery | 90000 ms | Includes 60s partition period before reconnect |
| 18 spammer_flood | 30000 ms | Despite spam, honest msg should arrive on stadium budget |
| 24 mixed_adversary | 30000 ms | Same |
| 25 low_battery | 30000 ms | Same |
| 26 high_churn | 30000 ms | Same |
| 28 message_storm | 5000 ms | Stricter: storm conditions, but tail must not balloon |
| 29 large_payload | 30000 ms | 1MB photo at simulated bandwidth |
| 30 cold_start_2_users | 500 ms | Same as scenario 01 |

## Why these numbers
"Useful service" for a user-facing mesh app means: the message arrives
fast enough that the user does not assume failure. From UX research:
- < 1 second feels instant
- 1–10 seconds: user looks for a progress indicator
- 10–30 seconds: user starts wondering if it's broken
- > 30 seconds: user assumes failure unless told otherwise

These budgets are p99 — 1 message in 100 may be slower; that's a UX
papercut, not a protocol failure.

## What is NOT gated
- Scale tests at full N (60k) — current sims run at validated smaller
  scales, and latency at larger scales is dominated by hop count which
  scales O(log N) in dense topologies. Re-evaluate budgets when running
  with `MESH_FULL_SCALE=1`.
- Group F privacy scenarios (31–34) — no delivery latency to measure.
- Adversarial cliff sweeps — characterise the cliff, not latency.

## When budgets fail
A budget violation is a real regression. Investigate before relaxing
the budget. Typical causes:
- Channel param change (jitter range raised)
- Gossip rebroadcast probability lowered (slower flood)
- New per-hop processing cost (e.g., heavier signature check)
