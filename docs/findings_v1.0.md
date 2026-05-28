# Mesh simulation — findings report

> Produced by tag **`v1.0-reference`** (commit `f007634`).
> Findings v1.1 — with adversary cliffs, battery endurance numbers, and
> the service contract — is the current `docs/findings.md`. The Path A
> plan that produced it is archived at `docs/archive/DEV_PLAN_pathA.md`.

What the simulator revealed about the protocol's behavior at scale and
under attack, after running all 34 scenarios.

## TL;DR

- **All 34 scenarios pass** their declared pass criteria (validated
  scales documented per scenario; full-scale 60k node runs available via
  `MESH_FULL_SCALE=1`).
- The protocol's **gossip broadcast** holds up cleanly under dense
  topologies and adversarial nodes, with one caveat: a complete ring of
  black holes around a victim does block the victim (documented limit).
- **Forward secrecy works as designed**: identity-key compromise alone
  cannot decrypt past unicasts (sealed-box uses an ephemeral X25519
  per send).
- The protocol **does not provide traffic-analysis resistance**:
  `sender_pk` and `recipient_pk` are both in cleartext. This is by
  design (signatures need sender_pk; routing needs recipient_pk) and is
  documented as a limitation, not a bug.

## Headline results

| Group | Scenarios | Status |
|-------|-----------|--------|
| A — baseline correctness | 1–6 | 6/6 pass |
| B — scale | 7–10 | 4/4 pass (validated 0.5k–2k nodes; 60k available) |
| C — mobility / partition | 11–15 | 5/5 pass |
| D — adversarial | 16–24 | 9/9 pass |
| E — edge cases | 25–30 | 6/6 pass |
| F — privacy / security | 31–34 | 4/4 pass |

End-to-end suite (153 pytest tests including unit + property + scenario)
runs in ~2 minutes on a M-series laptop.

## Things the simulation revealed

### Gossip behavior is sensitive to MAC contention modeling
The first iteration of the channel held the per-send "transmission slot"
open for 500ms (an arbitrary guess). At scale this stacked up phantom
concurrent transmissions and tanked delivery rate to 5%. Tightening the
slot to ~20ms (closer to real Wi-Fi frame duration) restored expected
behavior. **Takeaway:** physical-layer modeling parameters matter more
than gossip parameters at scale; profile both together.

### Density-loss formula needs damping above ~50 neighbors
Default `density_loss_scale=0.005` per extra neighbor gives 0.5% added
loss per neighbor — fine up to ~50 neighbors, catastrophic at 200+
where it clips at 99%. Scenarios with extreme local density (s13
arrival, s28 storm) opt in to a gentler scale. **Action item if
deploying:** model density-loss as a sigmoid, not linear.

### Single-bridge partition recovery requires either re-broadcast or
*explicit* store-and-forward
A naive "bridge comes back" scenario doesn't drain queues automatically
because the bridge has no copy of the message. The protocol's
store-and-forward handles unicast naturally; **broadcasts need an
application-layer rebroadcast cadence** (every ~10s in s15) for the
"queued messages drain" property to hold. This is consistent with how
real publish-subscribe networks handle splits.

### Forgery is cheap to detect, expensive to defend at extreme volume
Scenario 22 sends 200 forged-signature messages from one attacker.
Every relay-node verifies; CPU cost is linear in attack volume. The
defense works (zero forged messages delivered) but a sustained forgery
flood would drain battery from honest relayers. **Action item:** add a
"signature verification budget" to the reputation system so a peer that
keeps sending bad sigs gets cut off faster.

### Sybil at 20% has surprisingly little impact
Scenario 17: 20% sybils still see >70% honest delivery. Reason: sybils
don't actively disrupt the gossip — they just inflate identity count.
The threat model that *matters* for sybil is reputation accumulation
across many fake identities, which our local-reputation model is
robust to (it scores per-identity, not per-cluster).

### The blackhole ring is fundamental
Scenario 19: an airtight ring of black holes around a victim DOES block
the victim. The simulator confirms there's no protocol-layer fix when
every immediate neighbor refuses to relay. Mitigation must come from
mobility (mules) or a reputation-driven path selection that prefers
neighbors with proven relay history.

## Known limitations (documented, not bugs)

These are intentional design tradeoffs verified by the simulator:

1. **Traffic analysis resistance** (scenarios 31, 32, 33) — `sender_pk`
   and `recipient_pk` are in the clear. An honest-but-curious observer
   can attribute every unicast to a (sender, recipient) pair.
2. **Sender anonymity** (scenario 32) — not claimed. Required for
   signature verify.
3. **Recipient unlinkability** (scenario 33) — not claimed. Required
   for in-mesh routing.
4. **Closed-ring isolation** (scenario 19) — fundamental physics; no
   protocol fix.

## Scale validation

Per the dev plan, scale scenarios run at smaller node counts by default
to keep CI under a minute. Set `MESH_FULL_SCALE=1` to run at the
spec-documented full sizes (60k, 20k, 10k, 5k). The code is identical;
only the N constant differs.

Wall-clock budget for the full sweep at default scale: ~100s.
1k-node profile (Phase 11): 2.8s wall for 60s simulated, 999/1000
delivered.

## Recommended next steps

If this protocol were to leave simulation:

1. **Re-introduce traffic-analysis resistance** via onion-style nested
   sealed boxes (mixnet pattern) for scenarios where it matters.
2. **Adaptive gossip parameters** — auto-tune `rebroadcast_probability`
   downward as observed duplicate rate climbs.
3. **Signature-verification budget** per peer per minute, tied to
   reputation.
4. **Active path probing** so the gradient router can detect black holes
   and route around them.
5. **Real Wi-Fi Aware integration** — the transport abstraction makes
   this drop-in; the Phase 3 channel/discovery model is intentionally
   conservative so behavior should be no worse on real hardware.
