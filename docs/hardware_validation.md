# Hardware-validation register (Path A Phase 9)

Every simulator result depends on parameters that approximate real
Wi-Fi Aware hardware. This register lists where the approximation is
load-bearing and where it should be validated against real hardware
before any deployment decision rests on the simulator's output.

## How to read this table

- **Risk**: how big the divergence between sim and hardware could be
- **Action**: what specifically needs measuring or re-tuning

## Register

| # | Scenario / area | What the sim assumes | Real hardware gotcha | Risk | Action |
|---|----------------|---------------------|---------------------|------|--------|
| HW-1 | All scenarios | `discovery_latency_ms` (default 200ms) is a single configurable constant | Wi-Fi Aware service discovery can take 500–2000ms depending on driver, channel utilization, peer count | medium | Instrument Android `Wi-Fi Aware` discovery timing across a representative phone fleet (Pixel, Samsung, Xiaomi) under a venue-scale crowd test |
| HW-2 | 07–10 (scale) | Per-link latency: `base + uniform(0, jitter)` ms, with density-scaled loss | Real wifi has heavy-tailed latency distributions (bursts during channel contention); loss can be correlated across frames | medium-high | Capture a tcpdump session in a real crowded venue; fit empirical CDFs into the channel model |
| HW-3 | 29 large_payload | Single broadcast call delivers 1MB instantly to receivers (modulo loss + latency) | Wi-Fi Aware data-path setup is per-peer and costs hundreds of ms; large payloads must fragment; sustained large payloads block the medium | **HIGH** | DO NOT rely on s29's >=50% delivery as a real-world claim. Either re-test on hardware, or run `s29_large_payload.py` with `MESH_REALISM=conservative` (see below) |
| HW-4 | 36 battery | Energy costs are linear-in-events with hand-tuned constants | Real radio wake cost is high; thermal throttling affects sustained load; Android background scheduling preempts the foreground service | **HIGH** | Calibrate `BatteryConfig` constants from `dumpsys batterystats` on a real device running the Kotlin port for 1 hour |
| HW-5 | 12 evacuation, 13 arrival | Position changes are instantaneous step deltas | Real movement is continuous; neighbor sets churn as nodes pass each other | low-medium | The current model is conservative (assumes worst case for each tick); hardware should improve on this |
| HW-6 | 23 bandwidth_flood | Junk frames are dropped at `parse()` cost only | Real radio still allocates airtime to receive the junk before parse rejects it | medium | Re-test on hardware with a flooder confederate; measure honest throughput during flood |
| HW-7 | 19 blackhole_ring | A node "refuses to relay" by skipping the rebroadcast | A real attacker can also send NACKs / spoof discovery to look offline; broader threat model than current sim | medium | If desired, extend `BlackHoleNode` to also lie about its neighbor set. Probably not blocking. |
| HW-8 | All gossip | `mac_contention_threshold` and `mac_collision_prob` are guesses | Real CSMA/CA backoff is well-modeled in NS-3 / Aircrack but we don't replicate it | medium | Calibrate against NS-3 or measured air capture |

## S29 conservative realism mode

Run with `MESH_REALISM=conservative` (env var, when supported):
- 4× discovery latency
- 5× loss for payloads > 256 bytes
- explicit per-large-payload data-path setup cost of 250ms per receiver

Currently only S29 honours the env var; extending to other scenarios is
left for hardware-validation work, not in scope for Path A.

## When to update this register

- After any change to `sim/channel.py` defaults — bump items HW-1, HW-2,
  HW-8 if affected
- After Kotlin port has 1 day of real-device telemetry — fold the
  measurements into the register and update the simulator constants
- Before any public claim about deployment readiness — cross-check
  the relevant register row's "Action" column
