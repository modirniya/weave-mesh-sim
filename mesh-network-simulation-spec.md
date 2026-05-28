# Mesh Network Simulation — Project Specification

> A spec document for Claude Code (Opus 4.7) to implement and validate a peer-to-peer mesh networking protocol entirely in simulation, with no Android or app development in scope.

---

## 1. Project Purpose

Build a **standalone simulation framework** that designs, implements, and verifies a mesh networking protocol intended for large in-person gatherings (stadiums, festivals, protests, disaster zones). The protocol must support:

- **Public broadcast** ("social media" mode) — every message visible to everyone in propagation range, gossip-propagated through multi-hop relay
- **Private unicast** — encrypted messages routed from sender to a specific intended recipient through multiple intermediate nodes

The simulation must run entirely on a developer laptop. There is **no Android code, no mobile app, no real radios** in scope. The Wi-Fi Aware transport is *modeled* as an abstract medium — the simulator treats virtual nodes as if they were communicating over Wi-Fi Aware, including realistic range limits, latency, packet loss, and channel congestion.

The goal is to prove the protocol works (or identify where it breaks) before any real-world implementation is attempted.

---

## 2. Out of Scope

To avoid ambiguity, the following are explicitly **NOT** part of this project:

- Any Android code, Kotlin, Java, or Gradle setup
- Any Flutter, Dart mobile, iOS, or React Native code
- Any UI, mobile screens, or visual front-end (a CLI / text dashboard / matplotlib visualization is fine; no GUI app)
- Any real Wi-Fi Aware API calls or hardware testing
- Any backend server, cloud infrastructure, push notifications, or REST APIs
- Any production deployment, signing, packaging, or app store work
- Any business logic specific to a particular event or venue brand

The deliverable is a **research-grade simulation codebase**, not a product.

---

## 3. Technology Choices

- **Language:** Python 3.11+ (preferred for rapid iteration, rich scientific libraries, AI-friendly)
- **Core dependencies allowed:** `numpy`, `scipy`, `networkx`, `matplotlib`, `cryptography` (for real crypto primitives), `pytest`, `simpy` or custom discrete-event scheduler, `rich` (for CLI output), `pyyaml` (config)
- **No external services.** Everything runs locally.
- **Reproducibility:** every test must accept a random seed and produce identical results on re-run with the same seed.

If a strong argument exists for a different language (e.g., Rust for performance at 50k+ nodes), document the tradeoff in `docs/LANGUAGE_DECISION.md` before switching.

---

## 4. Architecture

The codebase must be organized into **clean layers** with strict dependency direction (lower layers know nothing of higher layers):

```
┌─────────────────────────────────────────────────────┐
│ Test Harness / Scenario Runner                       │  ← orchestrates simulations
├─────────────────────────────────────────────────────┤
│ Simulator (World, Mobility, Channel Model)           │  ← physics + topology
├─────────────────────────────────────────────────────┤
│ Transport Interface (abstract)                       │  ← contract
├─────────────────────────────────────────────────────┤
│ Protocol Core (Routing, Gossip, Storage, Crypto)     │  ← the actual work
├─────────────────────────────────────────────────────┤
│ Node (state machine, message handlers)               │  ← per-node logic
└─────────────────────────────────────────────────────┘
```

### Required modules

- `mesh/node.py` — single node implementation, transport-agnostic
- `mesh/protocol/` — routing, gossip, dedup, TTL, storage, vector clocks
- `mesh/crypto/` — keypair generation, signing, end-to-end encryption (use real cryptography, not toy)
- `mesh/transport/base.py` — abstract Transport interface
- `mesh/transport/simulated.py` — in-memory simulated Wi-Fi-Aware-like transport
- `sim/world.py` — virtual 2D space, node positions, range calculations
- `sim/mobility.py` — movement models (static, random walk, stadium-arrival, halftime-flow, evacuation)
- `sim/channel.py` — latency, loss, congestion, MAC contention modeling
- `sim/scenarios/` — individual test scenarios (one file per scenario)
- `sim/metrics.py` — measurement collection (delivery rate, hop count, latency, battery proxy)
- `sim/visualize.py` — matplotlib-based heatmaps, propagation animations, topology plots
- `tests/` — pytest unit tests for protocol invariants
- `scenarios/` — high-level scenario configs (YAML)
- `docs/` — design docs as the project evolves

---

## 5. Protocol Requirements

The protocol must implement the following capabilities. Each is a discrete deliverable Claude Code should build and test.

### 5.1 Identity and crypto
- Each node has a long-lived Ed25519 keypair (identity)
- Each session generates an ephemeral X25519 keypair for forward secrecy
- Public broadcasts are signed but not encrypted
- Private messages are end-to-end encrypted (Noise protocol or libsodium-style sealed boxes)
- Message IDs are content-addressed (hash of payload + sender + nonce)

### 5.2 Peer discovery
- Simulate Wi-Fi Aware-style publish/subscribe service discovery
- Nodes within configurable radio range of each other "see" each other within a configurable discovery latency window
- Discovery is symmetric (if A sees B, B sees A)
- Range is configurable per scenario (default: 50m radius)

### 5.3 Broadcast gossip mode
- A node publishes a public message; it must propagate to every reachable node in the connected component
- Implement probabilistic gossip with configurable rebroadcast probability
- Implement counter-based suppression (don't rebroadcast if k copies already heard)
- Implement Bloom-filter-based deduplication
- Implement TTL (hop count) and message expiry (wall clock)
- Implement bounded message store per node (LRU eviction)

### 5.4 Private unicast routing
- Sender encrypts message to recipient's public key
- Implement at minimum two routing strategies, selectable per test:
  - **Epidemic / flooding** — message propagates via gossip until it reaches the recipient
  - **Gradient routing** — nodes maintain estimated "distance" to known recipients based on observed past contacts; messages prefer next-hops with shorter estimated distance
- Implement delivery acknowledgments (encrypted ack propagates back via the same mechanism)
- Handle the case where the recipient is offline or unreachable (store-and-forward with timeout)

### 5.5 Anti-abuse
- Rate limiting per identity (max messages per minute)
- Proof-of-work on message creation (configurable difficulty; can be near-zero for tests)
- Local reputation tracking (a node downgrades peers that send invalid/spam messages)
- Signature verification on every relayed message

---

## 6. Simulation Environment

### 6.1 Virtual world
- 2D plane with configurable dimensions (default: 200m × 150m for stadium, scalable to 1km × 1km for festival, 5km × 5km for disaster zone)
- Optional obstacles (concrete walls, partitions) that block or attenuate signal
- Per-node battery proxy that decreases with discovery activity, message processing, and data path setup

### 6.2 Channel model
- Configurable propagation range (default 50m, line-of-sight)
- Configurable packet loss (default 5%, scales up with neighbor density)
- Configurable latency (default 50-500ms, scales up with density)
- MAC-layer contention modeling: when N nodes try to transmit simultaneously in overlapping range, simulate collisions
- Optional Rayleigh fading or simple distance-based RSSI model

### 6.3 Mobility models
- **Static** — nodes don't move (worst case for partitioned scenarios)
- **Random walk** — nodes drift slowly
- **Pedestrian flow** — directed movement along corridors (halftime bathroom run, post-event egress)
- **Cluster formation** — nodes gather around hotspots (food courts, stages, exits)
- **Evacuation** — all nodes flow toward exits when triggered
- **Arrival** — nodes spawn at gates and disperse to seats

### 6.4 Bad actor models
Required actor types:
- **Sybil attacker** — single physical attacker spawning N fake identities
- **Spammer** — sends valid messages at extreme rate
- **Eclipse attacker** — refuses to relay messages from specific victim nodes
- **Black hole** — accepts messages but never forwards
- **Gray hole** — selectively drops some messages, forwards others
- **Replay attacker** — captures old messages and re-injects them
- **Forgery attacker** — sends messages with invalid signatures
- **Bandwidth flooder** — saturates channel with junk to cause MAC contention
- **Honest-but-curious observer** — passive node that logs all observed traffic (for privacy analysis)

---

## 7. Test Scenarios (Required)

Claude Code must implement, at minimum, the scenarios below. Each scenario is a standalone Python file in `sim/scenarios/`, parameterized via a YAML config in `scenarios/`. Each scenario must:

1. Set a random seed for reproducibility
2. Construct the world, channel, nodes, and bad actors
3. Run the simulation to completion (or fixed duration)
4. Emit metrics (delivery rate, latency histogram, hop distribution, battery usage, dropped messages, partition events)
5. Optionally produce a visualization (PNG or animated GIF/MP4)

**Scenarios are not optional examples — they are acceptance tests.** Each must pass measurable success criteria documented in the scenario file itself.

### Required scenarios

#### Group A — Baseline correctness
1. `two_nodes_in_range` — single message delivery between two nodes
2. `linear_chain_10_nodes` — message hops linearly through 10 nodes
3. `star_topology` — one central hub, 20 leaves
4. `disconnected_partitions` — verify protocol does not crash when nodes are isolated
5. `single_node_broadcast` — verify graceful handling of no peers
6. `crypto_roundtrip` — verify signed broadcast and encrypted unicast across all routing modes

#### Group B — Scale tests
7. `stadium_60k_nodes_static` — 60,000 stationary nodes in stadium-shaped seating, message propagation from one seat
8. `festival_20k_nodes_random_walk` — 20,000 nodes wandering in a festival field, ongoing broadcast traffic
9. `urban_protest_10k_nodes` — 10,000 nodes along a 2km march route with movement
10. `disaster_zone_5k_nodes` — 5,000 nodes spread across a 5km square with very sparse connectivity

#### Group C — Mobility and partition healing
11. `halftime_flow` — stadium with 60k nodes, 20% of nodes flow to concourse for 15 minutes, return to seats; measure how messages move with them
12. `evacuation` — all nodes flow toward 4 exits simultaneously; measure mesh degradation
13. `arrival_wave` — nodes spawn at gates over a 60-minute window and disperse; measure when "global connectivity" emerges
14. `bridging_node` — two clusters separated by a wall; one node periodically walks between them; measure delivery via mule routing
15. `partition_recovery` — network splits into two halves for 5 minutes, then reconnects; verify queued messages drain correctly

#### Group D — Adversarial
16. `sybil_attack_1_pct` — 1% of nodes are sybil identities controlled by a single attacker
17. `sybil_attack_20_pct` — 20% sybil; measure protocol degradation
18. `spammer_flood` — 5 spammers each sending 100 msgs/sec; measure honest message delivery rate
19. `blackhole_ring` — ring of black hole nodes surrounding a victim; measure if alternate paths emerge
20. `eclipse_attack` — victim surrounded by attackers who refuse to relay their messages
21. `replay_attack` — attacker captures and re-injects messages from 5 min ago at high rate
22. `forgery_attack` — attacker sends mass messages with invalid signatures; measure CPU cost of verification
23. `bandwidth_flood` — attacker saturates MAC layer; measure honest throughput collapse and recovery
24. `mixed_adversary` — combination of sybil + spam + blackhole at realistic ratios (5% combined bad actors)

#### Group E — Edge cases and stress
25. `low_battery_nodes` — 30% of nodes have <10% battery and refuse to relay; measure delivery degradation
26. `high_churn` — nodes join and leave the network every 30 seconds (people walking in/out of venue)
27. `clock_skew` — nodes have unsynchronized clocks (±5 min); verify TTL and ordering still work
28. `message_storm` — 1000 nodes all post at the same instant (goal celebration); measure congestion behavior
29. `large_payload` — broadcast a 1MB photo through the mesh; measure data-path setup overhead
30. `cold_start_2_users` — only 2 nodes in a stadium of 60,000 non-app-users; verify they can still talk

#### Group F — Privacy and security properties
31. `traffic_analysis_resistance` — honest-but-curious observer tries to determine who is talking to whom; measure metadata leakage
32. `sender_anonymity` — verify that intermediate relayers cannot determine original sender (where the protocol claims to)
33. `recipient_unlinkability` — verify that observers can't link two messages to the same recipient
34. `forward_secrecy` — compromise a node's long-term key; verify past messages remain unrecoverable

**Each scenario must define explicit pass/fail criteria.** Example for `stadium_60k_nodes_static`:
> PASS if: ≥95% of nodes within the connected component receive the broadcast within 60 seconds simulated time, with median hop count ≤ 15, and no node consumes > 5% simulated battery.

---

## 8. Metrics to Collect

For every simulation run, the framework must emit:

- **Delivery rate** — fraction of intended recipients that received a given message
- **Delivery latency** — distribution (p50, p90, p99) of time from send to receive
- **Hop count** — distribution of how many relays a message traversed
- **Duplicate rate** — fraction of messages received more than once per node
- **Bandwidth consumption** — total bytes transmitted per node per simulated minute
- **Battery proxy** — synthetic energy units consumed per node
- **Partition events** — when and how long the network was split
- **Adversarial impact** — delta in honest-user metrics when bad actors are present
- **MAC contention rate** — fraction of transmissions that collided
- **Cryptographic cost** — CPU time spent on signature verification per node

Metrics must be exported as both JSON (for diffing across runs) and human-readable summaries.

---

## 9. Visualization Requirements

The framework must support, at minimum:

- 2D scatter plot of node positions with color-coded message-received state at time t
- Animated propagation visualization (GIF or MP4) showing a message spreading through the mesh
- Heatmap of message density / channel congestion
- Topology graph (networkx) showing current connectivity
- Time-series plot of delivery rate vs. simulated time for batch broadcasts

Visualizations should be optional (controlled by a `--visualize` flag) since they add runtime cost.

---

## 10. Development Workflow Expectations

Claude Code should follow this workflow:

1. **Build bottom-up.** Start with crypto primitives, then transport, then single-node logic, then simulator harness, then scenarios. Do not build top-down.
2. **Test-first for the protocol core.** Every protocol invariant gets a pytest unit test before scenarios are built on top.
3. **One scenario at a time.** Implement scenario N, verify it passes, commit, then move to N+1. Do not stub multiple scenarios.
4. **Document design decisions.** When a non-obvious choice is made (e.g., why gradient routing over AODV), write a short `docs/decisions/NNN-title.md` file explaining the tradeoff.
5. **Profile before scaling.** Before running 60k-node scenarios, profile a 1k-node run and document where time is spent. Optimize hot loops only when justified by profiling.
6. **Determinism.** Every test must produce identical output for the same seed. If a scenario is flaky, treat that as a bug, not a feature.
7. **No silent failures.** Every dropped message, every failed delivery, every protocol violation is logged.

---

## 11. Repository Layout (Expected)

```
mesh-sim/
├── README.md
├── pyproject.toml
├── mesh/
│   ├── __init__.py
│   ├── node.py
│   ├── crypto/
│   ├── protocol/
│   └── transport/
├── sim/
│   ├── world.py
│   ├── mobility.py
│   ├── channel.py
│   ├── metrics.py
│   ├── visualize.py
│   └── scenarios/
│       ├── 01_two_nodes.py
│       ├── 02_linear_chain.py
│       └── ...
├── scenarios/                    # YAML configs
├── tests/
│   ├── test_crypto.py
│   ├── test_gossip.py
│   ├── test_routing.py
│   └── ...
├── docs/
│   ├── architecture.md
│   ├── protocol_spec.md
│   └── decisions/
├── results/                      # JSON metric outputs (gitignored except samples)
└── visualizations/               # PNG/GIF outputs (gitignored except samples)
```

---

## 12. Acceptance Criteria for the Project

The project is considered complete when:

1. All 34 required scenarios are implemented, runnable, and emit metrics
2. All scenarios meet their documented pass criteria, OR the failure is documented as a known protocol limitation with a written explanation
3. The protocol core has ≥80% test coverage via pytest
4. The codebase runs end-to-end on a fresh machine via documented setup steps in `README.md`
5. A summary report (`docs/findings.md`) is written, describing what the simulation revealed about the protocol's behavior at scale and under attack
6. Visualizations for at least 5 representative scenarios are committed as sample outputs

---

## 13. Tone and Approach for Claude Code

- Prefer **correctness over cleverness.** A slow, readable, correct implementation beats a fast obscure one.
- When uncertain about a protocol choice, **implement the simpler option first** and document the alternative in `docs/decisions/`. Don't try to design the perfect protocol — iterate.
- Comment liberally on **why**, sparsely on **what.** Code shows what; comments explain rationale.
- When a scenario fails, **don't paper over it.** Either fix the protocol or document the failure as a known limitation.
- Treat the simulator itself as a product. Bugs in the simulator invalidate every result it produces.

---

## 14. Open Questions for the Implementer to Resolve

The following are intentionally left for Claude Code to decide and document:

- Discrete-event vs. fixed-timestep simulation (recommend discrete-event for large N)
- Whether to use Python `asyncio`, `simpy`, or a custom event loop
- How to model Wi-Fi Aware data path setup cost vs. discovery message cost
- Specific gossip parameters (rebroadcast probability, counter threshold) — should be tunable, not hardcoded
- Format and granularity of the logged event stream

Document the decision and rationale for each in `docs/decisions/`.

---

*End of specification. Begin with `README.md` and `docs/architecture.md`, then build bottom-up.*
