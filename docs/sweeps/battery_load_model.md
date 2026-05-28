# Battery endurance load model

Operating assumptions for scenario S36 (3-hour battery endurance test).

## Realistic gathering load
- **3 hours simulated** — typical stadium event or festival session
- **N nodes**: default 500 (validated scale); full-scale 60,000 via
  `MESH_FULL_SCALE=1` env var
- **Continuous discovery cycles**: every node ticks discovery once per
  60 sim seconds (180 ticks over 3h)
- **Broadcast load**: average 1 publish per node per 5 minutes (chatter)
  — Poisson-distributed, ~36 publishes per node over 3h
- **Unicast load**: average 1 unicast per node per 10 minutes (DMs) —
  ~18 unicasts per node, sent to a random other node, primed sessions
- **Mobility**: ClusterFormationMobility around 4 hotspots, slow drift

## Energy cost assumptions
From `sim/battery.py` defaults:
- discovery tick: 0.00005 units
- send: 0.0002 / KB
- verify: 0.00001 per signature
- idle: 0.000001 / sim-second

Calibration intent: a node receiving and verifying ~1000 messages per
minute over 3 hours should consume the "verify" component on the order
of a single-digit percent of its budget. The ratios are deliberately
generous toward send/verify because real Wi-Fi Aware will dominate
those buckets.

## Targets (the *pass* criteria for S36)
- **Median node** consumes ≤ 25% of initial battery over 3 hours
- **p95 node** (the busiest 5%) consumes ≤ 60%
- No node dies during the run (battery > 0 at all times)

## Why these thresholds
The implicit deployment target is a phone running the mesh app in a
foreground service for 8+ hours (full event day + transit). If the app
consumes more than 25% of battery in 3 hours, no user will keep the app
foreground for the trip home. The p95 figure protects against a few
unlucky nodes (high-degree neighbours of the chatty ones) draining
disproportionately.

## Calibration vs. real hardware
These numbers are calibrated *internally* against the simulator's cost
model. They are NOT calibrated against measured Wi-Fi Aware power draw
on real Android hardware. The hardware-validation register
(`docs/hardware_validation.md`, Phase 9) flags this dependency. Treat
S36's numbers as a *relative* indicator: changes to gossip frequency
or verify load will move the numbers proportionally on real hardware,
even if absolute drain is off.

## When to revisit
- After Phase 9 (HW validation) calibrates the cost-per-byte constants
- After the Kotlin port has real Android battery telemetry to compare
