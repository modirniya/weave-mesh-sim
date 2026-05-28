# Mesh Network Simulation — Development Plan

This plan breaks the full spec (`mesh-network-simulation-spec.md`) into ordered, individually-shippable phases. It follows the spec's mandated **bottom-up** build order (§10.1) and **one-scenario-at-a-time** rule (§10.3).

## Plan-wide conventions

These apply to **every phase below** — they are not repeated per phase.

- **Git checkpoint at the end of every chunk.** No phase or sub-chunk is "done" until it is committed. Commit message format: `phaseN.M: <short description>` (e.g., `phase1.2: ed25519 sign/verify with property tests`). One commit per chunk minimum; multiple is fine.
- **Test gate.** Every chunk lands with pytest tests that exercise the new code. CI-equivalent local run (`pytest -x`) must be green before the commit. Protocol-core chunks must include **property-based tests** (Hypothesis) for invariants, not only example tests.
- **Determinism gate.** Anything that touches RNG, scheduling, or message ordering ships with a test that runs the same code twice with the same seed and asserts byte-identical output. Failures here block the commit (per spec §10.6).
- **No silent failures.** Every dropped message / failed delivery / protocol violation must be logged through a single structured logger from day one. Tests assert on those logs where relevant.
- **Decision docs.** When a chunk requires a non-obvious choice (gossip parameters, scheduler library, routing strategy default, etc.), the chunk ships with an ADR at `docs/decisions/NNN-title.md`. The ADR is part of the same commit.
- **Coverage tracking.** From Phase 1 onward, each commit must not lower protocol-core test coverage. Final target: ≥80% on `mesh/` (spec §12.3).
- **No scenario stubs.** Implementing scenario N means it runs to completion and emits real metrics. If it cannot pass its own criteria, that failure is documented in `docs/findings.md` in the same commit — it is not a TODO.

---

## Phase 0 — Repo bootstrap

**Goal:** make the repo buildable, testable, and version-controlled. Nothing protocol-related yet.

**Deliverables**
- `git init`, initial commit of the spec + `CLAUDE.md` already present
- `pyproject.toml` (Python 3.11+, deps from spec §3)
- `.gitignore` (Python, venv, `results/`, `visualizations/` except samples)
- Directory skeleton matching spec §11 — empty `__init__.py` files only, no logic
- `pytest.ini` / `pyproject.toml` test config with: `--strict-markers`, `-ra`, deterministic-by-default
- `tests/test_smoke.py` — single trivial test proving the harness runs
- `README.md` setup steps (install, test) — minimal, to be expanded later
- `Makefile` or `justfile` with `install`, `test`, `lint`, `coverage` targets
- Optional: `pre-commit` config with `ruff` + `mypy` (strict) on `mesh/` only

**Exit criteria**
- `pytest` returns 0 with the smoke test passing
- `ruff check .` returns 0
- `mypy mesh/` returns 0 (vacuously, but the config is wired)

**Git checkpoint:** `phase0: repo bootstrap, build and test harness green`

---

## Phase 1 — Crypto primitives (spec §5.1)

**Goal:** real, verified cryptographic building blocks before anything else uses them.

### 1.1 Identity keys (Ed25519)
- `mesh/crypto/identity.py` — keypair generation, serialize/deserialize, sign, verify
- Tests: round-trip, tampered-message rejection, wrong-key rejection, deterministic-from-seed
- Property tests: any byte string can be signed and verified; any single-bit flip fails verification

### 1.2 Session keys (X25519)
- `mesh/crypto/session.py` — ephemeral keypair, ECDH shared secret
- Tests: both sides derive the same secret; secrets differ across sessions; rejection of malformed peer keys

### 1.3 Sealed-box encryption for unicast
- `mesh/crypto/sealed.py` — encrypt-to-public-key, decrypt-with-private-key (use `cryptography` AEAD on top of X25519)
- Tests: round-trip, ciphertext tampering rejected, wrong recipient cannot decrypt, replay of identical plaintext yields different ciphertext (nonce)
- **ADR `docs/decisions/001-sealed-box-over-noise.md`** if going simpler than full Noise; spec §5.1 allows either

### 1.4 Content-addressed message IDs
- `mesh/crypto/msgid.py` — `id = hash(payload || sender_pubkey || nonce)`
- Tests: collision sanity, deterministic, ID changes on any input change

**Exit criteria for Phase 1**
- 100% line coverage on `mesh/crypto/`
- All tests pass; property tests run ≥200 examples each
- No `# TODO` markers in `mesh/crypto/`

**Git checkpoint:** `phase1: ed25519/x25519/sealed-box/msgid primitives with property tests`

---

## Phase 2 — Transport abstraction

**Goal:** define the contract between protocol and world, then implement the in-memory version.

### 2.1 Abstract transport
- `mesh/transport/base.py` — abstract base class: `send(dest_neighbor, frame)`, `recv() -> AsyncIterator[frame]`, `local_id`, `neighbors()`
- Document the contract: best-effort delivery, no ordering guarantees, frames are opaque bytes
- Tests: subclass enforcement, abstract methods raise

### 2.2 Simulated Wi-Fi-Aware-like transport
- `mesh/transport/simulated.py` — in-memory transport bound to a `World` instance
- Models: discovery latency window, configurable radio range, symmetric visibility
- Tests:
  - Two transports in range exchange a frame end-to-end
  - Two transports out of range see no frames
  - Discovery is symmetric (A→B implies B→A) — property test over random positions
  - Frame delivery is deterministic given seed

**Exit criteria**
- A pair of nodes can exchange a raw frame via the simulated transport in a unit test
- ≥95% coverage on `mesh/transport/`

**Git checkpoint:** `phase2: transport interface + simulated Wi-Fi-Aware transport`

---

## Phase 3 — Simulator core (world, channel, scheduler)

**Goal:** the physics layer the transport sits on. This is where the determinism and event-loop decisions land.

### 3.1 Scheduler decision
- **ADR `docs/decisions/002-event-loop-choice.md`** — discrete-event (recommended) vs. fixed-timestep, and `simpy` vs. `asyncio` vs. custom (spec §14)
- Choose one, implement it, do not introduce a second

### 3.2 World
- `sim/world.py` — 2D plane, node positions, range queries (use a spatial index — `scipy.spatial.cKDTree` — from the start; brute force will not survive Phase 11)
- Tests: range queries return correct neighbor sets; positions are mutable and queries reflect updates; KDTree results match brute-force on small N

### 3.3 Channel
- `sim/channel.py` — latency (configurable distribution), packet loss (default 5%, density-scaling), MAC contention (collision when N overlapping transmitters fire simultaneously)
- Tests:
  - Loss rate over 10k trials matches configured rate within tolerance
  - Latency distribution p50/p90 within tolerance
  - Two simultaneous transmitters in overlapping range produce at least one collision in deterministic test
  - Same seed → identical event log

### 3.4 Minimal mobility (static + random walk only)
- `sim/mobility.py` — `StaticMobility`, `RandomWalkMobility` (other models deferred to Phase 9)
- Tests: static positions never change; random walk respects bounds; seed reproducibility

**Exit criteria**
- A node placed in the world can send a frame to a neighbor through transport → channel → transport, with loss and latency applied
- Determinism test: full 100-tick simulation produces identical event log across two runs

**Git checkpoint:** `phase3: world, channel, scheduler, minimal mobility — deterministic`

---

## Phase 4 — Node + protocol core (broadcast only)

**Goal:** a node that can participate in gossip broadcast. Unicast deferred to Phase 6.

### 4.1 Node state machine
- `mesh/node.py` — transport-agnostic node: identity, message store, send/receive loop, handler dispatch
- Tests: state transitions, handler registration, graceful no-peer behavior

### 4.2 Gossip + dedup + TTL
- `mesh/protocol/gossip.py` — probabilistic gossip with **tunable** rebroadcast probability and **tunable** counter-based suppression (spec §14: must not be hardcoded)
- `mesh/protocol/dedup.py` — Bloom filter dedup
- `mesh/protocol/storage.py` — bounded LRU message store
- TTL (hop count) and wall-clock expiry on every message
- **ADR `docs/decisions/003-gossip-defaults.md`** documenting initial parameter choices and how to retune

### 4.3 Protocol invariant tests (Hypothesis)
- Messages never loop forever (TTL terminates)
- Dedup never lets a node process the same message ID twice
- LRU eviction never drops a message currently being relayed in-flight without logging
- Bloom filter false-positive rate stays under configured ceiling at configured load

**Exit criteria**
- Two nodes in range: one broadcasts, the other receives — full pytest test
- Three nodes in a chain: middle relays — full pytest test (this is the seed of scenario 1 & 2)
- ≥80% coverage on `mesh/protocol/`

**Git checkpoint:** `phase4: node + gossip/dedup/TTL/storage with property tests`

---

## Phase 5 — Metrics + structured logging skeleton

**Goal:** measurement infrastructure must exist **before** scenarios start producing results, or scenarios will be rewritten later.

**Deliverables**
- `sim/metrics.py` — collector with: delivery rate, latency histogram, hop distribution, duplicate rate, bandwidth per node, partition events, MAC contention rate
- JSON export (for diffing across runs) + human-readable summary (use `rich`)
- Structured event logger (one source of truth for "no silent failures"); JSONL format
- Tests: synthetic event streams produce expected metric outputs; JSON schema is stable across runs

**Exit criteria**
- Running the Phase-4 two-node test through the metrics collector produces a valid JSON metrics file
- Schema versioned (`metrics_schema_version` field) so future changes are detectable

**Git checkpoint:** `phase5: metrics collector + structured event log, JSON + human summaries`

---

## Phase 6 — Group A scenarios (baseline correctness, spec §7 Group A)

**Goal:** the 6 baseline scenarios. Each is its own sub-chunk with its own commit.

For **every** scenario in this and all later groups:
- Lives at `sim/scenarios/NN_name.py` with YAML config at `scenarios/NN_name.yaml`
- Sets a seed at the top
- Emits metrics JSON to `results/NN_name.json`
- Declares **explicit pass/fail criteria as a Python assertion or pytest test** — not just a comment
- Has a `pytest` test that runs the scenario and asserts the pass criteria

| # | Scenario | Sub-chunk commit |
|---|----------|------------------|
| 6.1 | `01_two_nodes_in_range` | `phase6.1: scenario 01 two_nodes_in_range passing` |
| 6.2 | `02_linear_chain_10_nodes` | `phase6.2: scenario 02 linear_chain_10_nodes passing` |
| 6.3 | `03_star_topology` | `phase6.3: scenario 03 star_topology passing` |
| 6.4 | `04_disconnected_partitions` | `phase6.4: scenario 04 disconnected_partitions passing` |
| 6.5 | `05_single_node_broadcast` | `phase6.5: scenario 05 single_node_broadcast no-crash` |
| 6.6 | `06_crypto_roundtrip` | `phase6.6: scenario 06 crypto_roundtrip across routing modes` |

**Exit criteria for Phase 6**
- All 6 scenarios runnable via `python -m sim.scenarios.NN_name` AND via `pytest tests/scenarios/test_groupA.py`
- All 6 pass their declared criteria

---

## Phase 7 — Private unicast routing (spec §5.4)

**Goal:** end-to-end encrypted unicast with at least two interchangeable routing strategies.

### 7.1 Epidemic/flooding unicast
- `mesh/protocol/routing/epidemic.py`
- Tests: delivery to known recipient; non-recipients cannot decrypt; bounded propagation

### 7.2 Gradient routing
- `mesh/protocol/routing/gradient.py` — maintain estimated distance to known recipients from observed contacts
- Tests: in a linear chain, gradient strictly improves hop count vs. epidemic; in a topology where gradient has no info, falls back gracefully

### 7.3 Encrypted acks
- Ack propagates back via the same mechanism; sender can confirm delivery
- Tests: ack arrives; ack cannot be forged by intermediates

### 7.4 Store-and-forward + timeout
- Recipient offline → message held; timeout → drop + log
- Tests: deferred delivery on reconnect; timeout fires deterministically

- **ADR `docs/decisions/004-routing-strategy-default.md`** — which strategy is the default and why

**Exit criteria**
- Both strategies are swappable via scenario config (single config knob)
- Cross-strategy parity test: same scenario, both strategies, both deliver (latency/hops may differ)

**Git checkpoint:** `phase7: unicast routing — epidemic + gradient + acks + store-and-forward`

---

## Phase 8 — Anti-abuse (spec §5.5)

**Goal:** the protocol must defend itself before adversarial scenarios are run against it.

### 8.1 Rate limiting per identity
- Token bucket per sender pubkey
- Tests: legitimate traffic unaffected; over-rate sender's messages dropped + logged

### 8.2 Proof-of-work on creation
- Configurable difficulty (near-zero in tests, tunable up)
- Tests: messages with insufficient PoW rejected; PoW cost scales as expected with difficulty

### 8.3 Local reputation
- Track invalid/spam signals per peer; downgrade peers above threshold
- Tests: a peer sending invalid signatures gets downgraded after N offenses; downgrade reduces but does not eliminate relay weight (configurable)

### 8.4 Signature verification on every relayed message
- Tests: unsigned/invalid-signature messages are dropped at relay boundary, not just at destination

**Exit criteria**
- All four anti-abuse mechanisms toggleable via config
- Anti-abuse mechanisms covered by both unit tests and a small integration test (one node spammer vs. honest node)

**Git checkpoint:** `phase8: anti-abuse — rate limit, PoW, reputation, signature verify on relay`

---

## Phase 9 — Full mobility models + obstacles + battery proxy (spec §6.1, §6.3)

**Goal:** the rest of the physics needed by Group C and onward.

### 9.1 Mobility models
- `PedestrianFlowMobility`, `ClusterFormationMobility`, `EvacuationMobility`, `ArrivalMobility`
- Tests per model: invariants (e.g., evacuation reduces avg distance to exits over time; arrival nodes spawn at gates only)

### 9.2 Obstacles
- Walls / partitions that block or attenuate signal
- Tests: range query respects obstacles; attenuation affects loss rate as configured

### 9.3 Battery proxy
- Energy units consumed per discovery cycle, per message processed, per data-path setup
- Tests: battery monotonically decreases under load; idle node decays slowly

**Exit criteria**
- A scenario can compose `World + obstacles + any mobility model + battery` without code changes to those modules

**Git checkpoint:** `phase9: full mobility models, obstacles, battery proxy`

---

## Phase 10 — Visualization (spec §9)

**Goal:** all five required visualizations, gated behind `--visualize`.

**Deliverables**
- `sim/visualize.py`: 2D scatter w/ message-received coloring, animated propagation (GIF or MP4), congestion heatmap, networkx topology graph, time-series delivery curve
- CLI flag `--visualize` per scenario; off by default to keep test runtime down
- Tests: each function runs without exception on a tiny fixture and produces a non-empty output file (visual correctness is reviewed by eye, not asserted)

**Exit criteria**
- All five visualization types reachable from at least one scenario

**Git checkpoint:** `phase10: visualization — scatter, animation, heatmap, topology, time-series`

---

## Phase 11 — Profiling pass (spec §10.5, mandatory before Group B)

**Goal:** profile a 1k-node run **before** attempting 60k. Optimize only what profiling justifies.

**Deliverables**
- `docs/profiling/1k_run.md` — flame graph (e.g., `py-spy`), top 10 hot functions, memory peak, time per simulated second
- Specific optimizations applied (vectorize range queries, batch frame delivery, etc.) with before/after numbers in the doc
- No optimization without a before/after measurement in the doc

**Exit criteria**
- 1k-node, 60-simulated-second broadcast run completes in a documented budget (e.g., <60s wall time on the dev machine) — exact target set in the profiling doc

**Git checkpoint:** `phase11: profiling pass on 1k-node run, hot loops optimized`

---

## Phase 12 — Group B scenarios (scale, spec §7 Group B)

Each its own sub-chunk and commit.

| # | Scenario | Commit |
|---|----------|--------|
| 12.1 | `07_stadium_60k_nodes_static` | `phase12.1: scenario 07 stadium 60k static passing` |
| 12.2 | `08_festival_20k_nodes_random_walk` | `phase12.2: scenario 08 festival 20k random walk` |
| 12.3 | `09_urban_protest_10k_nodes` | `phase12.3: scenario 09 urban protest 10k` |
| 12.4 | `10_disaster_zone_5k_nodes` | `phase12.4: scenario 10 disaster zone 5k sparse` |

If a scenario cannot meet its declared pass criteria, document the failure in `docs/findings.md` in the same commit. Do not delete the assertion; xfail it with reason.

---

## Phase 13 — Group C scenarios (mobility & partition healing)

| # | Scenario | Commit |
|---|----------|--------|
| 13.1 | `11_halftime_flow` | `phase13.1: scenario 11 halftime flow` |
| 13.2 | `12_evacuation` | `phase13.2: scenario 12 evacuation` |
| 13.3 | `13_arrival_wave` | `phase13.3: scenario 13 arrival wave` |
| 13.4 | `14_bridging_node` | `phase13.4: scenario 14 bridging node (mule routing)` |
| 13.5 | `15_partition_recovery` | `phase13.5: scenario 15 partition recovery, queue drain` |

---

## Phase 14 — Bad actor models (spec §6.4)

**Goal:** implement all 9 attacker types as reusable node subclasses **before** the Group D scenarios that consume them.

**Deliverables (one sub-chunk per actor, all under `mesh/adversary/`)**
- 14.1 Sybil attacker
- 14.2 Spammer
- 14.3 Eclipse attacker
- 14.4 Black hole
- 14.5 Gray hole
- 14.6 Replay attacker
- 14.7 Forgery attacker
- 14.8 Bandwidth flooder
- 14.9 Honest-but-curious observer (passive logger for privacy analysis)

Each actor ships with a unit test proving the misbehavior is actually performed (e.g., black hole receives but never forwards — assert on event log).

**Git checkpoint per actor:** `phase14.N: <actor> implemented with behavior test`

---

## Phase 15 — Group D scenarios (adversarial)

| # | Scenario | Commit |
|---|----------|--------|
| 15.1 | `16_sybil_attack_1_pct` | `phase15.1: sybil 1%` |
| 15.2 | `17_sybil_attack_20_pct` | `phase15.2: sybil 20% — degradation measured` |
| 15.3 | `18_spammer_flood` | `phase15.3: spammer flood` |
| 15.4 | `19_blackhole_ring` | `phase15.4: blackhole ring` |
| 15.5 | `20_eclipse_attack` | `phase15.5: eclipse attack` |
| 15.6 | `21_replay_attack` | `phase15.6: replay attack` |
| 15.7 | `22_forgery_attack` | `phase15.7: forgery attack — verify CPU cost` |
| 15.8 | `23_bandwidth_flood` | `phase15.8: bandwidth flood — throughput collapse + recovery` |
| 15.9 | `24_mixed_adversary` | `phase15.9: mixed adversary (5% combined)` |

---

## Phase 16 — Group E scenarios (edge cases & stress)

| # | Scenario | Commit |
|---|----------|--------|
| 16.1 | `25_low_battery_nodes` | `phase16.1: low battery degradation` |
| 16.2 | `26_high_churn` | `phase16.2: high churn join/leave every 30s` |
| 16.3 | `27_clock_skew` | `phase16.3: clock skew ±5min — TTL+ordering ok` |
| 16.4 | `28_message_storm` | `phase16.4: 1000-node simultaneous post` |
| 16.5 | `29_large_payload` | `phase16.5: 1MB photo broadcast` |
| 16.6 | `30_cold_start_2_users` | `phase16.6: 2 users in 60k stadium` |

---

## Phase 17 — Group F scenarios (privacy & security properties)

These often require new measurement code in `sim/metrics.py` (metadata-leakage measurement, linkability analysis). Build the measurement first, then the scenario.

| # | Scenario | Commit |
|---|----------|--------|
| 17.1 | `31_traffic_analysis_resistance` | `phase17.1: traffic analysis resistance` |
| 17.2 | `32_sender_anonymity` | `phase17.2: sender anonymity from relayers` |
| 17.3 | `33_recipient_unlinkability` | `phase17.3: recipient unlinkability` |
| 17.4 | `34_forward_secrecy` | `phase17.4: forward secrecy on long-term key compromise` |

---

## Phase 18 — Project completion (spec §12)

**Goal:** meet the project-level acceptance criteria.

**Deliverables**
- `docs/findings.md` — what the simulation revealed: where the protocol works, where it breaks, what surprised the implementer, recommended next steps
- ≥5 representative sample visualizations committed under `visualizations/samples/`
- `README.md` end-to-end setup instructions verified on a clean checkout (`pip install -e .`, `pytest`, `python -m sim.scenarios.01_two_nodes_in_range`)
- `pytest --cov=mesh` shows ≥80% on protocol core
- Full scenario sweep script: `make run-all-scenarios` produces a JSON metrics bundle for all 34
- A short `docs/known_limitations.md` aggregating every xfailed scenario and its reason

**Exit criteria (= project complete per spec §12)**
- All 34 scenarios runnable and either passing or documented-as-known-limitation
- ≥80% protocol coverage
- Fresh-machine setup works
- `docs/findings.md` exists and is substantive
- ≥5 sample visualizations committed

**Git checkpoint:** `phase18: project acceptance criteria met — findings, samples, coverage, fresh-machine setup`

---

## Quick reference: phase order

```
0  Bootstrap                              → green pytest
1  Crypto                                 → 100% coverage on mesh/crypto
2  Transport (abstract + simulated)      → 2-node frame exchange
3  Simulator core (world/channel/sched)  → deterministic event log
4  Node + gossip broadcast               → 3-node relay test
5  Metrics + structured logging          → JSON schema stable
6  Group A scenarios (1–6)               → 6 baseline scenarios pass
7  Unicast routing (epidemic + gradient) → swappable strategies
8  Anti-abuse                             → 4 mechanisms toggleable
9  Mobility, obstacles, battery          → full physics
10 Visualization                          → 5 chart types
11 Profiling pass                         → 1k-run budget met
12 Group B (7–10)   scale                 → up to 60k nodes
13 Group C (11–15)  mobility/partition    → 5 scenarios
14 Bad actors (9 types)                   → behavior tests
15 Group D (16–24)  adversarial           → 9 scenarios
16 Group E (25–30)  edge cases            → 6 scenarios
17 Group F (31–34)  privacy/security      → 4 scenarios
18 Completion: findings, samples, README → spec §12 met
```
