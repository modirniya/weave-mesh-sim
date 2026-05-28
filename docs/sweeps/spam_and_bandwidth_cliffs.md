# Spam-rate and bandwidth-flood cliff sweeps (Path A Phase 4)

## Spam sweep
- N_HONEST=60, 3 spammers, rates {1, 5, 10, 25, 50, 100, 250, 500, 1000} Hz
- Rate limit: 30 msgs/min per identity (default)
- 3 seeds per rate (27 runs total)

**Result:** no cliff found in the sampled range. Even at 1000 Hz,
honest mean delivery rate stays above 50%. The rate limiter intercepts
the spam at first hop — anything above the 0.5 Hz cap from one identity
gets dropped before propagation.

**Interpretation:** the rate limiter IS the protocol's defense.
Increasing the attacker's send rate doesn't help them once the cap is
exceeded. The protocol's resistance to volumetric spam is determined by
the rate-limit configuration, not by the attacker's effort.

**When this breaks:** if the rate-limit window logic regresses, or if
the cap is raised significantly. Re-run after any change to
`mesh/protocol/antiabuse.py`.

## Bandwidth-flood sweep
- N=50, 1 flooder, rate × size grid: rate ∈ {10, 100, 500, 1000} Hz,
  size ∈ {64, 256, 1024, 4096} B (16 combos)
- 3 seeds per combo (48 runs total)

**Result:** no combo produced mean honest delivery rate below 50%.

**Interpretation:** junk frames fail `parse()` at every receiver before
they ever reach the gossip layer. The cost is on the receivers (parse
attempt + log entry), but the gossip system itself is unaffected. This
is a function of having a magic-byte-validated wire format — pure-junk
broadcasts are O(1) to reject.

**Caveat:** what the sim does NOT capture is MAC-layer airtime
contention from the flooder occupying the radio. The current channel
model decrements concurrent-tx counters on schedule and per-frame, so a
high-rate flood does increase contention probability, but the magnitude
may be conservative relative to real Wi-Fi Aware behaviour. This is
listed in `docs/hardware_validation.md` (Phase 9) as a known
parameter-calibration risk.

## Both sweeps share a pattern
The protocol resists volumetric attacks via two complementary mechanisms:
1. **Rate limit at the application layer** (spam) — caps per-identity throughput
2. **Magic-byte parse rejection** (junk) — drops malformed input cheaply

Real-world Wi-Fi Aware deployments will need the rate-limit cap
recalibrated to match observed legitimate traffic patterns and a
hardware-derived sense of MAC contention behaviour.
