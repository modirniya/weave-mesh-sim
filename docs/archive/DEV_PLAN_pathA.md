# Mesh Network Simulation — Path A Development Plan (Simulation Hardening)

Follow-on to `docs/DEV_PLAN.md`. The original plan delivered a spec-complete
v1.0-reference: 34 scenarios, 153 tests, 89% protocol-core coverage. Path A
is about turning that artifact into something defensible — closing the gaps
external review flagged before this code becomes the Kotlin port's oracle.

## What this plan exists to address

External review of v1.0-reference identified specific weaknesses. This plan
closes each, in priority order:

1. **No wire-format fuzzing.** `Frame.parse()` has unit tests for known bad
   inputs but no Hypothesis-driven random fuzzing. An attacker on a real radio
   will absolutely try malformed inputs we never imagined.
2. **No adversary parameter sweeps.** We know we survive 20% Sybil. We don't
   know whether the cliff is at 21% or 60%. Same for spam rate, flood intensity.
3. **No long-duration battery measurement.** The single number that decides
   Android viability — total energy consumed per node over a 3-hour session
   at scale — is not produced by any current scenario.
4. **No worst-case latency gates.** Pass criteria are delivery-rate based; a
   regression where delivery stays high but latency collapses would slip through.
5. **Replay test only covers the easy case.** Sybil cluster replays of valid
   recent messages may cause amplification drain that the current S21 misses.
6. **No network-merge scenario.** Two networks that grew independently then
   merge (two stadiums emptying into one subway station) is realistic and
   probably revealing — currently untested.
7. **Determinism only verified on one machine.** Cross-OS / cross-architecture
   determinism is a stronger claim and load-bearing for reproducibility.
8. **No project-internal onboarding doc.** `CLAUDE.md` exists; no
   `CONTRIBUTING.md` or `ARCHITECTURE.md` for the human or AI who arrives in
   3 months to start the Kotlin port.
9. **`docs/findings.md` doesn't state the service contract.** "What is the
   largest gathering at which this protocol provides useful service, and what
   does useful mean?" is the question a deployment decision needs answered;
   the current findings doc dodges it.
10. **Two scenarios may be too kind.** S29 1MB payload at 50% delivery is
    suspicious; S28 message storm passes at 10% mean DR which could be
    "first publisher gets through, other 99 don't" disguised as bad-but-acceptable.

## Plan-wide conventions

Same as `docs/DEV_PLAN.md` — repeated here in summary only:

- **Git checkpoint per chunk.** Format: `pathA-phaseN.M: <short description>`.
- **Test gate.** Every chunk lands with pytest tests; suite must be green
  before commit.
- **Determinism gate.** Anything touching RNG ships with a same-seed-identical
  test. Cross-machine determinism is its own phase (Phase 10).
- **No silent failures.** Every dropped message goes through the structured
  logger.
- **No scenario stubs.** New scenarios (S35–S40) ship runnable and
  measurement-producing, with explicit pass criteria.
- **Coverage non-regression.** Protocol-core coverage must stay ≥89%.
- **Real crypto only.** Same rule as v1.0.

## What gets a tag

- `v1.0-reference` — at Phase 0 (the frozen artifact that produced
  `docs/findings.md`)
- `v1.1-hardened` — at Phase 13 (Path A complete)
- An intermediate `v1.0.1-prekotlin` tag after Phase 2 (the pre-Kotlin
  essentials), to mark the minimum bar for starting the Android port.

---

## Phase 0 — Freeze v1.0-reference  ✅ DONE

**Goal:** the v1.0 simulation artifact is permanently citeable. `docs/findings.md`
will point at a specific tag, not a moving HEAD.

**Status:** completed inline before Path A started.

**Delivered**
- `v1.0-reference` tag created (commit f007634)
- `CHANGELOG.md` bootstrapped with full v1.0 entry

**Git checkpoint:** *(no separate commit; tag points at f007634 from Phase 18)*

---

## Phase 0.5 — Event-log schema freeze  ✅ DONE

**Goal:** the structured event log is the simulator's primary oracle. Its
kind set and semantics must be a versioned contract before hardening
work begins, otherwise Path A phases that consume the log (parameter
sweeps, replay amplification, golden tests) sit on shifting ground.

**Status:** completed inline before the hardening phases.

**Delivered**
- `mesh/protocol/event_schema.py` — `EVENT_SCHEMA_VERSION = "1.0.0"`,
  30 `EventSpec` entries (kind, category, description, extras keys),
  `CANONICAL_EVENT_KINDS` frozenset
- `EventLog(validate_kinds=True)` strict mode raises on unregistered kinds
- `event_schema_version` field added to every `MetricsReport`
- `tests/test_event_schema.py` — 7 tests including a corpus-wide check that
  every kind emitted across Group A scenarios is registered
- `tests/test_golden_logs.py` + `tests/golden_logs/` — snapshot regression
  tests for scenarios 1–6 (hybrid storage: full events for small logs,
  hash+counts for large ones)
- `tests/regen_golden_logs.py` — deliberate-human regen entry point

**Why this is Phase 0.5, not "deferred work"**
Without the schema freeze, later hardening phases produce non-comparable
artifacts: a Sybil sweep at week 1 and the same sweep at week 6 might
diverge because someone renamed an event between them and only the
metrics layer noticed. Freezing the schema here makes every later
phase's outputs commensurable with v1.0-reference.

**Git checkpoint:** `pathA-phase0.5: event schema freeze + golden logs`

---

## Phase 1 — Sybil cliff parameter sweep (pre-Kotlin essential #1)

**Goal:** replace "we survive 20%" with "we survive up to X%, break at Y%".

### 1.1 Sweep harness
- `sim/sweeps/sybil.py` — runs a parameterized version of the s17 scenario
  for sybil fractions in `{0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60}`
- Each ratio runs N=5 seeds (the cliff is statistical; one seed lies)
- Output: `results/sweeps/sybil_cliff.json` — rows of
  `(ratio, seed, honest_delivery_rate, latency_p99_ms, MAC_contention_rate)`

### 1.2 Scenario S35
- `sim/scenarios/s35_sybil_cliff.py` — runs the sweep, fits a sigmoid /
  step function to find the "cliff point" where mean honest delivery drops
  below 50% across seeds
- Pass criteria: cliff is **identified** (i.e., the sweep produces a defined
  inflection point with confidence) and the fitted cliff ratio is **>=20%**
  (the original spec already validated 20%; anything lower is a regression)

### 1.3 Documentation
- `docs/findings_v1.1.md` (Phase 12) will incorporate the cliff value;
  for now write `docs/sweeps/sybil_cliff.md` with the curve + the fitted point
- Visualization: matplotlib plot of `delivery_rate vs sybil_fraction` with
  error bars across seeds, committed under `visualizations/samples/`

**Exit criteria**
- 65-run sweep (13 ratios × 5 seeds) completes in <2 min wall time
- JSON output exists; cliff plot exists; cliff value documented

**Git checkpoint:** `pathA-phase1: sybil cliff parameter sweep — cliff identified at <X>%`

---

## Phase 2 — Battery endurance at scale (pre-Kotlin essential #2)

**Goal:** produce the single number that determines Android viability — total
simulated energy consumed per node over a 3-hour session under realistic load.

### 2.1 Realistic load model
- Define "realistic 3-hour gathering load" as a config:
  - 60k nodes (full-scale, opt-in via `MESH_FULL_SCALE` or accept default 2k)
  - Continuous discovery cycles
  - 1 broadcast per node per 5 minutes (avg) — chatter
  - 1 unicast per node per 10 minutes (avg) — DMs
  - Mobility: ClusterFormationMobility around 4 hotspots
- Document the load assumptions in `docs/sweeps/battery_load_model.md` and
  reference them in `docs/findings_v1.1.md` so any "X% battery used" number
  has explicit operating conditions attached

### 2.2 Scenario S36
- `sim/scenarios/s36_battery_endurance_3hr.py`
- Simulated duration: 3 hours (10800s) wall — at the 1k-profile rate
  (2.8s wall / 60s sim) this is ~8 min wall at full scale, more if 60k
- Emits per-node battery consumption breakdown (discovery / send / verify / idle)
- Pass criteria:
  - **Median node** consumes <= 25% of initial battery over 3 hours
  - **p95 node** (the busiest 5%) consumes <= 60%
  - No node dies during the run (battery > 0 at all times)
- These thresholds derive from a target of "8+ hour phone day with mesh app
  in foreground service" — document the derivation in the load-model doc

### 2.3 Visualization
- Histogram of per-node battery consumption at simulation end
- Time-series of mean and p95 battery level
- Both committed under `visualizations/samples/s36_*`

**Exit criteria**
- Run completes deterministically
- Per-node energy breakdown matches expected qualitative shape (verify cost
  dominates discovery, etc.) — sanity check in test
- Pass thresholds either met OR documented as a known viability constraint
  for the Kotlin port (e.g., "verify cost will require batch sig verification
  on Android")

**Git checkpoint:** `pathA-phase2: battery endurance 3hr scenario — median <X>%, p95 <Y>%`

---

## ★ PRE-KOTLIN GATE ★

**At this point, tag `v1.0.1-prekotlin`.** The Sybil cliff and battery
endurance numbers are now known; the Android implementation has the
constraints it needs. Path A continues below for paper / public release
readiness, but Kotlin work can legitimately start now.

```sh
git tag -a v1.0.1-prekotlin -m "Sybil cliff + battery endurance characterized; safe to begin Kotlin port"
```

Update `CHANGELOG.md`.

---

## Phase 3 — Wire-format fuzzing

**Goal:** `Frame.parse()` does not crash on any input. An attacker on a real
radio sends whatever they want.

### 3.1 Hypothesis fuzz target
- `tests/test_parse_fuzz.py` — Hypothesis strategy producing arbitrary bytes
  in `[0, 8192]` and asserting `parse(buf)` either returns a valid Frame or
  raises `ValueError` — never any other exception type, never a crash
- `max_examples=2000`, `deadline=None`
- Add a corpus directory `tests/fuzz_corpus/` for failing inputs that
  Hypothesis surfaces so they become permanent regression tests

### 3.2 Targeted bad-input tests
Beyond pure-random, exhaustive on specific malformations:
- Truncation at every byte boundary (`for n in range(0, header_size)`)
- Each length field individually overflowed
- Each fixed-size field with one less / one more byte
- Magic byte tampered to every possible value
- Version byte set to anything other than 1
- Payload length field claiming a length larger than the buffer

### 3.3 Memory safety
- Bound on `payload_len` to prevent absurd allocations (e.g., reject
  payload_len > 16 MB at parse time)
- Test: a parse with payload_len = 2^31 fails fast, does not allocate

**Exit criteria**
- 2000-example Hypothesis run produces zero non-ValueError exceptions
- Any historical failures from the run are committed to `tests/fuzz_corpus/`
- `parse()` rejects payload_len > 16 MB with a specific ValueError

**Git checkpoint:** `pathA-phase3: parse() fuzzed against 2000+ random inputs, zero crashes`

---

## Phase 4 — Spammer & bandwidth-flood parameter sweeps

**Goal:** find the cliffs for the other two volumetric attacks.

### 4.1 Spammer rate sweep
- Sweep `rate_hz` in `{1, 5, 10, 25, 50, 100, 250, 500, 1000, 2500}` with
  3 seeds each
- Rate limit fixed at 30 msgs/min per identity (the default from Phase 8)
- Output: cliff point at which honest delivery drops below 50%
- Expected outcome: the rate limit *is* the cliff — anything above its
  threshold gets dropped at first hop. If not, the rate limit isn't doing
  its job.

### 4.2 Bandwidth flood intensity sweep
- Sweep `(rate_hz, junk_size)` pairs in a grid:
  rate ∈ {10, 100, 1000, 5000}, junk_size ∈ {64, 256, 1024, 4096}
- 3 seeds each
- Output: cliff plot — at what junk-bandwidth product does honest p99
  latency exceed 1 second / honest delivery rate drop below 50%

### 4.3 Outputs
- `sim/scenarios/s37_spammer_cliff.py`, `s38_bandwidth_flood_cliff.py`
- JSON results, sigmoid fits, plots, sweep docs

**Exit criteria**
- Both cliffs identified with confidence intervals
- Documented in `docs/sweeps/` with explicit "we survive up to X, break at Y"
  statements
- Pass criteria for the scenarios themselves: the cliff exists and is found

**Git checkpoint:** `pathA-phase4: spam + bandwidth-flood cliffs characterized`

---

## Phase 5 — Replay amplification under Sybil

**Goal:** verify that replays of *valid recent* messages by a coordinated
Sybil cluster do not cause battery-draining amplification.

### 5.1 Scenario S39
- `sim/scenarios/s39_replay_amplification_sybil.py`
- 200 honest nodes, 20 Sybil identities (10% — known-survivable from Phase 1)
- All 20 Sybils run `ReplayAttackerNode`; they capture every honest broadcast
  and the entire Sybil cluster replays the captured corpus every 5 seconds
- Measure on every honest node:
  - Total CPU time spent on signature verification (proxy: count of verify
    events)
  - Total bytes received (junk + valid)
  - Battery drain rate vs. baseline (no attackers)

### 5.2 Pass criteria
- Honest delivery rate not degraded vs. baseline (dedup catches replays)
- Honest median battery drain is no more than **1.5×** the baseline
  (some extra verify cost is inevitable; 50% headroom is reasonable)
- If the test fails, it is documented as a known limitation requiring
  *signature verification budget* (already mentioned as future work in
  `docs/findings.md`) — implement it here if necessary

### 5.3 If verification budget is needed
- Add `SignatureVerificationBudget` to `AntiAbuseConfig` —
  per-peer cap of N verifications per minute, peers exceeding it get downgraded
- Re-run S39; it should pass with the budget enabled

**Exit criteria**
- Either the protocol passes S39 as-is, or a verification-budget mechanism
  was added and the scenario passes with it enabled

**Git checkpoint:** `pathA-phase5: replay amplification — protocol survives <details>`

---

## Phase 6 — Merge two independently-grown networks

**Goal:** scenario for two stadiums emptying into one subway station —
different message histories, different gossip parameter values potentially,
different node sets.

### 6.1 Scenario S40
- `sim/scenarios/s40_merge_two_networks.py`
- Phase 1: build two LabContexts (call them North and South) on disjoint
  position regions, each populated with 200 nodes, each running its own
  scheduler instance
- Each network runs for 10 simulated minutes independently, generating
  ~50 broadcasts per network in the message store
- Phase 2: merge — move all nodes into a single shared world; rebuild
  spatial index; re-prime discovery; observe the next 5 simulated minutes

### 6.2 What to measure
- How long until each network's message corpus is observable by the other
  side? (Dedup should not block this — the bloom filters of South have
  never seen North's msg_ids)
- Are there any *protocol* incompatibilities exposed? (Different gossip
  parameters per network is the obvious one — test both same-params and
  different-params variants)
- Does any node's message store overflow on merge? (Two 50-message stores
  merging may exceed `store_capacity`)

### 6.3 Pass criteria
- No crashes
- At least 80% of cross-network messages are observable on the other side
  within 5 minutes of merge
- Store overflow, if it happens, is gracefully logged (no silent eviction)

**Git checkpoint:** `pathA-phase6: network-merge scenario s40 passing`

---

## Phase 7 — Worst-case latency gates on existing scenarios

**Goal:** stop letting "high delivery, terrible latency" regressions through.

### 7.1 Audit existing pass criteria
Walk all 34 scenarios. For each that has a delivery-rate gate, ask:
"What latency would still be a usable user experience for this scenario?"

For example:
- S07 stadium: p99 latency for stadium-wide broadcast must be < 30 seconds
  (people will lose interest beyond that)
- S11 halftime flow: p99 latency must be < 60 seconds (people care less about
  speed during a slow event)
- S28 storm: latency gate replaced by publisher-fairness metric (Phase 8)

### 7.2 Add gates
Update each scenario's `pass_criteria` to include the latency check. Where
the existing scenario doesn't already meet a sensible latency target, the
test is allowed to xfail — but the xfail must be documented in
`docs/known_limitations.md` and addressed in `docs/findings_v1.1.md`.

### 7.3 Latency budget doc
- `docs/latency_budgets.md` — table of every scenario with its delivery,
  p50, p90, p99 gates and the rationale for each

**Exit criteria**
- All 34 scenarios have explicit latency gates (or documented xfails)
- All gates either pass or are documented as known limits

**Git checkpoint:** `pathA-phase7: latency gates added to all 34 scenarios`

---

## Phase 8 — S28 message storm: publisher-fairness measurement

**Goal:** stop "first publisher's message gets through, 99 others don't"
from being acceptable behaviour disguised as "10% mean delivery rate".

### 8.1 New metric
Add to `MetricsReport`: `delivery_rate_distribution` — the per-message
delivery rates as a vector, plus statistics on how *uniform* the
distribution is (e.g., Gini coefficient, fraction of messages with DR > 0.5).

### 8.2 Updated pass criteria for S28
- Mean DR ≥ 10% (existing)
- **AND** Gini coefficient on per-message DR < 0.5 (no one publisher
  starves the others)
- **AND** at least 30% of publishers see DR > 0.5 (broad participation)

If S28 fails the new criteria, the failure becomes a known limit — but
the *measurement* lives in metrics permanently.

### 8.3 Apply broadly
The Gini metric on per-message DR is useful in any scenario with concurrent
publishers. Add it to the metrics report unconditionally; existing
scenarios just don't gate on it.

**Git checkpoint:** `pathA-phase8: publisher-fairness metric + S28 stricter gate`

---

## Phase 9 — S29 1MB payload: realism caveats

**Goal:** flag where the simulator may be more generous than Wi-Fi Aware
hardware actually is.

### 9.1 Hardware-validation register
- `docs/hardware_validation.md` — list every scenario whose result depends
  on simulator parameters that have not been validated against real hardware
- For each entry: what would be different on real radios, how to test

### 9.2 S29 audit
Document the specific concerns:
- Data-path setup cost on Wi-Fi Aware is significant (~hundreds of ms
  per peer) — we model it as discovery latency but not as per-large-payload
  setup
- 1MB payload fragmentation is not modeled
- MAC behaviour with sustained large payloads is not modeled

Add `MESH_REALISM=conservative` mode to `s29_large_payload.py` that uses
more pessimistic channel parameters (4× discovery latency, 5× loss for
large payloads) and reruns the test. Document the divergence.

### 9.3 Generalize
Identify any other scenarios that may be optimistic: stadium-scale fast
delivery (S07), evacuation density spikes (S12), arrival wave gate
density (S13). Add an audit row for each.

**Git checkpoint:** `pathA-phase9: hardware-validation register + S29 realism mode`

---

## Phase 10 — Cross-machine determinism

**Goal:** "same seed produces same output" must hold on Linux and macOS,
on Intel and Apple Silicon, on different Python patch versions.

### 10.1 Reference output generation
- `sim/determinism_oracle.py` — runs a deterministic 10-scenario subset
  (the small-N ones from Group A) with a known seed, hashes the event log
  for each, and writes hashes to `tests/determinism_oracle.json`
- This file is committed and is the cross-machine reference

### 10.2 Cross-machine test
- `tests/test_determinism_cross_machine.py` — reruns the same 10 scenarios,
  re-hashes, compares to the committed reference
- If hashes differ, the test fails with a diff explanation
- Document the Python version, OS, CPU architecture used to generate the
  reference in `tests/determinism_oracle.json`

### 10.3 Investigate any non-determinism
Likely culprits if it fails:
- `dict` iteration order (should be insertion order in 3.7+ but worth verifying)
- Set iteration order (NOT insertion order; common bug)
- Floating-point operations in numpy/scipy (rarely an issue but possible)
- KDTree implementation details across scipy versions

Fix each by replacing nondeterministic constructs with explicit ordering.

### 10.4 Document
- `docs/determinism.md` — what is guaranteed, what is not (e.g.,
  matplotlib output may differ slightly), how to regenerate the oracle

**Exit criteria**
- Reference oracle committed
- Cross-machine test passes on the dev machine
- Documentation explains how to verify on a second machine

**Git checkpoint:** `pathA-phase10: cross-machine determinism oracle + test`

---

## Phase 11 — CONTRIBUTING + ARCHITECTURE for future-you

**Goal:** the human or AI who arrives in 3 months can be productive in 1 hour.

### 11.1 ARCHITECTURE.md
- High-level diagram (text/ASCII) of the 5-layer architecture
- Concrete file pointers for each layer
- The 3 most important invariants (transport-agnostic protocol, determinism,
  no silent failures) and where each is enforced
- The 5 bugs caught during v1.0 build, with file pointers — these are the
  *kinds* of bugs to expect in future modifications

### 11.2 CONTRIBUTING.md
- "How to add a scenario" — concrete 5-step recipe
- "How to add a new adversary" — pattern + file pointers
- "How to change a gossip parameter" — what tests will break, how to update
  them, why
- "What invalidates the findings" — list of changes that would force
  re-running the full sweep and re-issuing findings: any change to
  `mesh/protocol/gossip.py`, `sim/channel.py`, `mesh/crypto/`, scheduler

### 11.3 Update CLAUDE.md
- Add pointers to ARCHITECTURE.md and CONTRIBUTING.md
- Add a "before you change X, read Y" table for common-change scenarios

**Git checkpoint:** `pathA-phase11: ARCHITECTURE + CONTRIBUTING + CLAUDE.md updates`

---

## Phase 12 — Findings 2.0: the service contract

**Goal:** `docs/findings.md` answers the deployment question explicitly.

### 12.1 The contract section
A new section in findings that answers, in concrete numbers:

> *"At what scale does this protocol provide useful service, and what does
> useful mean?"*

Concrete contract format:
| Gathering type | Max nodes | Delivery rate guarantee | p99 latency guarantee | Sybil tolerance | Notes |
|----------------|-----------|------------------------|----------------------|----------------|-------|
| Stadium (dense) | 60k validated | ≥95% within 60s | <30s broadcast | <X% (Phase 1) | etc. |
| Festival (medium) | 20k | ≥80% within 30s | <60s | <X% | etc. |
| Protest (linear) | 10k | ≥70% within 60s | <90s | <X% | etc. |
| Disaster (sparse) | 5k | local cluster only | best-effort | n/a | partition fundamental |

### 12.2 Update existing findings
- Incorporate Sybil cliff (Phase 1)
- Incorporate battery endurance (Phase 2)
- Incorporate spam/bandwidth cliffs (Phase 4)
- Incorporate publisher fairness (Phase 8)
- Reference hardware-validation register (Phase 9)
- Reference determinism guarantee (Phase 10)

### 12.3 Migration note
Old `findings.md` becomes `findings_v1.0.md` (frozen with v1.0-reference).
New `findings.md` is the v1.1 version, with a header noting both tags.

**Git checkpoint:** `pathA-phase12: findings v1.1 with explicit service contract`

---

## Phase 13 — Tag v1.1-hardened

**Goal:** mark the new defensible artifact.

**Deliverables**
- Full suite run; all tests + scenarios pass; no xfails except those
  documented in `docs/known_limitations.md`
- Coverage check: `mesh/` ≥89% (no regression from v1.0)
- Re-run full sweep; verify wall time hasn't grown unreasonably (target:
  full sweep including S35–S40 still completes in <5 min)
- `CHANGELOG.md` entry for v1.1-hardened listing what changed since v1.0
- `git tag -a v1.1-hardened -m "Hardened simulation with adversary cliffs,
  battery endurance, fuzzing, cross-machine determinism, service contract"`

**Exit criteria (= Path A complete)**
- All 13 phases above shipped and committed
- v1.1-hardened tag created
- The 10 weaknesses listed at the top of this plan are all addressed
- `docs/findings.md` now answers the service-contract question

**Git checkpoint:** `pathA-phase13: tag v1.1-hardened, Path A complete`

---

## Quick reference: phase order

```
0    Tag v1.0-reference                             ✅ done
0.5  Event-log schema freeze + golden logs          ✅ done
1    Sybil cliff sweep                  [PRE-KOTLIN]   [ ~half day ]
2    Battery endurance 3hr              [PRE-KOTLIN]   [ ~half day ]
     ★ TAG v1.0.1-prekotlin — safe to start Android port
3    Wire-format fuzzing (Frame.parse)              [ ~half day ]
4    Spam + bandwidth-flood cliffs                  [ ~1 day ]
5    Replay amplification under Sybil               [ ~1 day  (+½ if budget needed) ]
6    Merge two networks (S40)                       [ ~1 day ]
7    Worst-case latency gates                       [ ~1 day ]
8    S28 publisher-fairness (Gini)                  [ ~half day ]
9    S29 realism caveats + HW validation register   [ ~half day ]
10   Cross-machine determinism oracle               [ ~1 day ]
11   ARCHITECTURE + CONTRIBUTING + CLAUDE updates   [ ~half day ]
12   Findings v1.1 service contract                 [ ~half day ]
13   Tag v1.1-hardened, Path A complete             [ < 5 min ]
─────────────────────────────────────────────────────────────────────
Total: ~7–8 days, roughly 1.5 weeks at sustainable pace
Pre-Kotlin subtotal: 1 day (Phases 0–2; 0 and 0.5 already done)
```

## What this plan does NOT do

These are intentionally out of scope for Path A — defer to Path B/C:

- No Kotlin port preparation (that's Path B)
- No product/UX questions (that's Path C)
- No new protocol features (gradient routing improvements, onion routing
  for traffic-analysis resistance, etc.) — those are research extensions,
  not hardening
- No additional bad-actor types — the 9 from spec §6.4 are sufficient for
  the cliff measurements; new adversary types should be motivated by
  specific hypothesised attacks, not added speculatively
- No alternative gossip protocols — Phase 3's parameter sweep is enough
  characterization for the current one

## What invalidates this plan

If any of these turn out to be true while executing Path A, stop and
re-plan:

- The Sybil cliff (Phase 1) is below 20% — that contradicts v1.0
  findings and means we have a regression to investigate before continuing
- Battery endurance (Phase 2) fails badly — median > 50% drain in 3 hours
  — Kotlin port becomes much harder; revisit verify-cost amortization
  before going further
- Cross-machine determinism (Phase 10) reveals nondeterminism in the
  protocol core — the v1.0 findings are then suspect and need
  regeneration, which pushes findings v1.1 (Phase 12) to a more invasive
  rewrite
- Wire-format fuzzing (Phase 3) finds a remotely-exploitable crash in
  `parse()` — fix immediately, regenerate v1.0 findings with the new
  parser, then resume Path A

---

*Path A delivers a defensible research artifact and a service contract.
Path B (Kotlin port) then has both a spec and an oracle. Path C (product)
can begin in parallel with Path B once `v1.0.1-prekotlin` is tagged.*
