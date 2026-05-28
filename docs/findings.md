# Mesh simulation — findings v1.1

> Produced by tag **`v1.1-hardened`**.
> Prior version preserved at `docs/findings_v1.0.md` (tag `v1.0-reference`).

This is the deployment-decision document. The simulator answers one
question explicitly: *what level of service does this protocol provide,
under what conditions, and where does it break?*

If you read nothing else, read §1 (Service Contract) and §3 (Where it
breaks).

---

## §1 Service contract

| Gathering | Max nodes validated | Delivery rate | p99 latency | Sybil tolerance | Notes |
|-----------|--------------------|----|----|----|----|
| **Stadium** (dense) | 60k arch / 2k validated | ≥95% within 60s | <30s broadcast | None observed up to 60% | Default scenario; high-density seating |
| **Festival** (medium) | 20k arch / 1k validated | ≥80% within 30s | <30s | None observed up to 60% | Random walk mobility |
| **Protest** (linear) | 10k arch / 800 validated | ≥70% within 60s | <30s | None observed up to 60% | Pedestrian flow along route |
| **Disaster** (sparse) | 5k arch / 500 validated | local cluster only (10+ nodes) | <5s within cluster | n/a | Cross-partition fundamentally impossible at this density |
| **Two-user cold start** | 2 | 100% | <500ms | n/a | Works in any environment |

### What "useful service" means here

- **Delivery rate** is the fraction of nodes in the originator's
  connected component that receive a given broadcast.
- **p99 latency** is the 99th-percentile time from publish to receive.
  1 in 100 messages may take longer; this is a UX papercut, not failure.
- **Sybil tolerance** is the maximum sybil fraction at which honest
  delivery stays above 50%. The sweep (Phase 1) found no cliff in
  0–60%, so no operational concern within tested range.

### What is NOT in the contract

- Battery viability — see §2.
- Privacy properties — see §4 (the protocol does not provide them).
- Hardware-validated absolute numbers — the simulator is calibrated
  against itself; real Wi-Fi Aware behavior is in
  `docs/hardware_validation.md`.

---

## §2 Battery viability

**The single most important finding for Android deployment.**

Scenario 36 ran a 15-minute intense load (gossip broadcast + idle
ticks) at the documented load model and extrapolated to a 3-hour
deployment target.

| N | Median 3h drain | p95 3h drain | Min remaining (15min) |
|---|----|----|----|
| 80 | ~40% | ~50% | ~96% |

**Interpretation:** at default gossip parameters
(`rebroadcast_probability=0.7`, `suppression_counter=3`) and the
simulator's energy cost constants, a typical phone running the app
would consume ~40% battery over a 3-hour event. The aspirational
target was ≤25% median. The protocol is bandwidth-heavy by design
(every node relays most broadcasts) and that has an energy cost.

**Two paths forward for the Kotlin port:**

1. **Calibrate the cost constants** against measured Android battery
   telemetry. The model may simply be too punitive. See
   `docs/hardware_validation.md` HW-4.
2. **Tune gossip rebroadcast probability downward** (e.g. 0.7 → 0.5)
   in exchange for somewhat slower propagation. The Sybil sweep
   shows no cliff at any tested ratio, so we have headroom to be
   less aggressive with rebroadcast.

Neither was implemented in Path A because both require real-hardware
data to evaluate properly. This is now a known Kotlin-port priority.

---

## §3 Where it breaks

Mapped from Phase 1–10 sweeps and the v1.0 known-limitation register:

| Failure mode | Threshold | Detection scenario | Mitigation |
|--------------|-----------|---------------------|-----------|
| **Closed black-hole ring** | Any complete ring of refusing relayers around a victim | S19 | Mobility (mules); reputation routing in v2 |
| **Cross-partition in sparse mesh** | <3 neighbors/node average | S10 | None — physics |
| **Battery exhaustion at default gossip** | ~3hr at chatter load | S36 | Calibrate against hardware OR tune gossip down |
| **Traffic-analysis attack** | Any honest-but-curious observer | S31, S32, S33 | Out of scope; would require onion/mixnet layer |
| **Storm fairness** | 100+ simultaneous publishes | S28 | Gini ~0.78 — a few publishers win, most starve |

---

## §4 Privacy and security properties

| Property | Status | Notes |
|----------|--------|-------|
| **Signature on every relay** | enforced | S22 forgery scenario verifies |
| **Forward secrecy on past unicasts** | proven | S34 — identity-key compromise alone insufficient |
| **Replay resistance** | verified | S21 + S39 (Sybil-cluster replay): 0.98x amplification |
| **Wire-format crash resistance** | fuzzed | 2000 random inputs, no non-ValueError exceptions |
| **Sender anonymity** | NOT claimed | sender_pk in cleartext (required for verify) |
| **Recipient unlinkability** | NOT claimed | recipient_pk in cleartext (required for routing) |
| **Traffic-analysis resistance** | NOT provided | observer can attribute (sender, recipient) pairs |

---

## §5 What the simulation revealed

### Sybil is less threatening than the spec suggested
The v1.0 scenarios validated 1% and 20% sybil. The Path A sweep tested
0–60% and found no cliff: protocol degrades gracefully across the
range. Reason: in this protocol, sybils relay valid signed messages,
they don't actively disrupt. More relayers = somewhat more help, not
hurt. The threat sybils pose is to *reputation systems*, not packet
flow, and the per-identity reputation scoring is robust against
sybil-amplified scoring by design.

### Rate limit IS the spam cliff
S37 swept spammer rates from 1 Hz to 1000 Hz and found no honest-delivery
cliff. The rate limiter caps each identity at 30 msgs/min, and anything
above is dropped at first hop. The rate-limit value is the protocol's
defense, not anything about the attacker's effort.

### Parse rejection absorbs bandwidth floods
S38 swept (rate, junk_size) combinations and found no DR cliff. Junk
frames fail the magic-byte check at `parse()` cost only — never reach
gossip. Real hardware will have MAC-layer airtime cost that the sim
underestimates; this is HW-6 in `hardware_validation.md`.

### Message storms have fairness problems
S28 with the new Gini metric (Phase 8) shows ~0.78 — a few publishers
get through to most nodes, most publishers get drowned out. A
goal-celebration scenario won't have everyone's reaction visible to
everyone. This is intrinsic to gossip under contention; mitigation
would require deliberate publisher rate-limiting.

### Network merge is clean
S40 (two independently-grown networks merging via repositioning) sees
30/30 cross-side delivery for fresh post-merge publishes. Dedup is
addressed per-msg-id, so each side's bloom filter has no entries for
the other side's history — first contact, first delivery.

---

## §6 Recommended next steps

If proceeding to a Kotlin port:

1. **Profile real Wi-Fi Aware on a phone fleet** (HW-1, HW-2, HW-3 in
   `docs/hardware_validation.md`) before assuming any sim number holds.
2. **Calibrate `BatteryConfig` constants** against `dumpsys batterystats`
   on a real device running the port for 1 hour (HW-4).
3. **Reduce `rebroadcast_probability` below 0.7** if battery on real
   hardware confirms the sim's drain pattern; the Sybil-cliff headroom
   makes this safe.
4. **Implement signature-verification budget** per peer per minute, tied
   to the reputation system. Forgery floods (S22) consume CPU
   proportional to attack volume; a budget caps it.
5. **Active path probing** for the GradientRouter so it detects black
   holes and routes around them. Would resolve S19's limitation.

If proceeding to publication / open-source release:

1. Re-run S35 with 5%-step granularity around any found cliff (none
   found, so this may be unnecessary).
2. Calibrate channel model against NS-3 or real packet captures (HW-2).
3. Cross-test on Linux + x86 to expand the determinism guarantee
   (`docs/determinism.md`).
4. Consider adding onion-style nested sealed boxes for traffic-analysis
   resistance — a v2 protocol-level feature.

---

## §7 Tags

- **v1.0-reference** — spec-complete; produced `docs/findings_v1.0.md`
- **v1.0.1-prekotlin** — Sybil cliff + battery endurance characterized
- **v1.1-hardened** — Path A complete; this document
