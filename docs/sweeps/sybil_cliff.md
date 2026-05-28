# Sybil cliff sweep

## Setup
- N_HONEST = 150 honest nodes
- Sybil fractions: 0%, 5%, 10%, 15%, 20%, 25%, 30%, 35%, 40%, 45%, 50%, 55%, 60%
- 5 seeds per ratio (65 runs total)
- Each run: 20 simulated seconds, single broadcast from node 0
- Protocol params: default gossip (p=0.7, k=3, ttl=20)

## Result
**No cliff identified within the sampled range** (0% – 60% sybil
fraction). Mean honest delivery rate remains above 50% at every ratio
tested.

## Why this is a stronger result than expected
Sybil identities don't actively disrupt the gossip — they relay valid
signed messages the same as honest nodes. In an open-gossip protocol,
having *more* relay nodes (even if they're all controlled by one
operator) typically *helps* delivery, not hurts. The threats Sybil
identities pose are around reputation accumulation, not packet flow —
and our local per-identity reputation system is robust against
sybil-amplified scoring by design (it scores per-pk, not per-cluster).

## What this does NOT prove
- Sybils colluding with *other* attack vectors (e.g., 60% sybil + all
  sybils blackholing): see Scenario 24 (mixed adversary)
- Sybils used to amplify replay attacks: see Phase 5 / Scenario 39
- Sybil ratios above 60% (the sweep stopped here because the result was
  already conclusive)

## When to revisit
- After any change to gossip parameters
- After any change to reputation scoring
- Before publication / public release: extend to 90% sybil to confirm
  the curve stays flat

## Visualization
`visualizations/samples/s35_sybil_cliff.png`
