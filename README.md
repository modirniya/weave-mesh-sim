# mesh-sim

A research-grade simulator for a peer-to-peer mesh networking protocol
designed for large in-person gatherings (stadiums, festivals, protests,
disaster zones). Built entirely in Python — no mobile code, no real
radios, no servers.

> **Honest framing:** the protocol works. The hard part was never the
> protocol; it's finding a use case where mesh beats infrastructure.
> See [`docs/findings.md`](docs/findings.md) for what the simulation
> proved, and where it breaks. The "robust but not necessarily useful"
> insight is the most valuable thing in the whole repo.

## What this is

A 40-scenario validation suite for a gossip + sealed-box-unicast mesh
protocol. Used as:

- A **reference implementation** of the protocol semantics. The
  Python sim is the spec; a future Kotlin/Swift/Rust port can use it
  as a parity oracle.
- A **research testbed** for distributed-systems coursework, gossip
  protocol experiments, DTN/mesh research.
- An **answer to the deployment question**: at what scale, with what
  adversary tolerance, with what latency — see the service contract
  in `docs/findings.md` §1.

## What it deliberately is NOT

- No Android / Kotlin / mobile code (the transport interface is the
  seam where real-radio code would plug in)
- No real Wi-Fi Aware hardware integration — the medium is *modeled*
- No UI beyond `matplotlib` charts and `rich`-table CLI summaries
- No backend / server / cloud / push code

## Quick start

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# the validation gate
pytest                       # full suite (~3 min)
pytest -m "not slow"         # skip large scenarios (~10s)

# individual scenario
python -m sim.scenarios.s01_two_nodes_in_range
python -m sim.scenarios.s07_stadium_60k_static                  # 2k validated
MESH_FULL_SCALE=1 python -m sim.scenarios.s07_stadium_60k_static  # 60k

# full sweep + visualizations
python -m sim.run_all        # all 40 scenarios → results/*.json + summary
python -m sim.make_samples   # sample visualizations
```

Requires Python 3.11+.

## What was built

| Group | What | Count |
|-------|------|------|
| **A** Baseline correctness | two-node delivery, linear chain, star, partitions, etc. | 6 scenarios |
| **B** Scale | stadium / festival / protest / disaster | 4 scenarios |
| **C** Mobility / partition healing | halftime flow, evacuation, arrival wave, mule routing | 5 scenarios |
| **D** Adversarial | 9 attacker types × scenarios | 9 scenarios |
| **E** Edge cases | low battery, churn, clock skew, message storm, 1MB payload, cold start | 6 scenarios |
| **F** Privacy / security | traffic analysis, sender anonymity, recipient unlinkability, forward secrecy | 4 scenarios |
| **Path A hardening** | Sybil cliff sweep, battery endurance, spam/flood cliffs, replay amplification, network merge | 6 scenarios |

## Service contract (TL;DR)

From `docs/findings.md` — what the simulator actually proves:

| Gathering | Validated scale | Delivery rate | p99 latency | Sybil tolerance |
|-----------|----------------|---------------|-------------|-----------------|
| Stadium (dense) | 2k validated / 60k arch | ≥95% in 60s | <30s | none found in 0–60% |
| Festival (medium) | 1k validated / 20k arch | ≥80% in 30s | <30s | none found in 0–60% |
| Protest (linear) | 800 validated / 10k arch | ≥70% in 60s | <30s | none found in 0–60% |
| Disaster (sparse) | 500 validated / 5k arch | local cluster only | <5s in cluster | physics-limited |

Documented limitations — see `docs/known_limitations.md`:
- Closed ring of black holes around a victim isolates them (no fix)
- Battery: ~40% median 3h drain at default gossip params (needs HW
  calibration or `rebroadcast_probability` tuning before deployment)
- No traffic-analysis resistance (sender_pk + recipient_pk in cleartext)
- Sub-3-neighbour density makes cross-partition delivery impossible

## Repository layout

```
mesh/                       protocol — transport-agnostic
  crypto/                   Ed25519, X25519, sealed-box, msg ids
  protocol/                 gossip, dedup, storage, routing, unicast, antiabuse, event schema
  transport/                abstract Transport + in-memory simulated
  adversary/                9 attacker subclasses
sim/                        the world the nodes live in
  world.py                  KDTree-indexed 2D plane
  channel.py                latency, loss, MAC contention
  scheduler.py              heap-based discrete-event
  mobility.py               6 mobility models
  battery.py                per-node energy proxy
  metrics.py                rolls up event logs → JSON metrics
  visualize.py              5 chart types
  harness.py                Lab.build() one-call setup
  scenarios/                40 scenarios (sNN_*.py)
  sweeps/                   parameter sweeps for cliff-finding
tests/                      185 tests: unit + property + scenario + fuzz
  golden_logs/              committed regression fixtures
docs/
  findings.md               THE SERVICE CONTRACT — start here
  known_limitations.md      what the protocol does NOT do
  decisions/                ADRs (ed25519, scheduler choice, etc.)
  hardware_validation.md    sim-vs-real-radio risk register
  determinism.md            cross-machine guarantees
  latency_budgets.md        per-scenario p99 caps
  sweeps/                   Sybil, spam, bandwidth, battery sweep results
ARCHITECTURE.md             60-second orientation for new contributors
CONTRIBUTING.md             change recipes; what invalidates findings
CHANGELOG.md                v1.0-reference → v1.0.1-prekotlin → v1.1-hardened
```

## Project status

- **40 scenarios** passing
- **185 tests** passing (unit + property + scenario + fuzz)
- **89%** coverage on protocol core
- **3 tagged releases**:
  - `v1.0-reference` — spec-complete (34 scenarios, 153 tests)
  - `v1.0.1-prekotlin` — Sybil cliff + battery endurance characterized
  - `v1.1-hardened` — Path A complete, defensible reference
- **Deterministic** — same seed → byte-identical event sequence on
  the same machine (cross-machine guarantee documented in
  `docs/determinism.md`)

## Origin

This project explored whether peer-to-peer mesh networking via Wi-Fi
Aware could replace cellular for in-person gatherings. The protocol
turned out to work fine. The use case for it didn't quite materialize —
which is itself a useful finding, documented honestly in
`docs/findings.md`.

The simulator is preserved here as:
1. A working reference implementation anyone can build on
2. A parity oracle if anyone wants to port to a real-radio platform
3. A demonstration of how to characterize a distributed protocol
   end-to-end (including the things it doesn't do)

If you're standing in the use-case gap this was looking for — a real
deployment where mesh genuinely beats infrastructure — the code is
here. Open an issue, fork, or just take whatever's useful.

## License

[MIT](LICENSE).

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). Read
[`ARCHITECTURE.md`](ARCHITECTURE.md) first for orientation.

Tests must stay green; protocol-core coverage must not regress below
80%. Anything that changes gossip / channel / scheduler defaults
re-issues `docs/findings.md` — see "what invalidates the findings" in
`CONTRIBUTING.md`.
