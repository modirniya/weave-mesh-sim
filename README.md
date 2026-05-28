# mesh-sim

Standalone simulation framework for a peer-to-peer mesh networking
protocol designed for large in-person gatherings (stadiums, festivals,
protests, disaster zones). **No mobile, no real radios, no servers** —
everything is laptop-runnable Python.

See [`mesh-network-simulation-spec.md`](mesh-network-simulation-spec.md)
for the full spec, [`docs/DEV_PLAN.md`](docs/DEV_PLAN.md) for the build
plan, and [`docs/findings.md`](docs/findings.md) for what the
simulation revealed.

## Setup (fresh machine)

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Requires **Python 3.11+**. Dependencies: numpy, scipy, networkx,
matplotlib, cryptography, pyyaml, rich, pytest, hypothesis, ruff.

## Run tests

```sh
pytest                       # full suite (~2 min)
pytest -m "not slow"         # skip large scenarios (~5s)
pytest --cov=mesh --cov=sim  # with coverage
```

## Run a scenario

```sh
python -m sim.scenarios.s01_two_nodes_in_range
python -m sim.scenarios.s07_stadium_60k_static   # default 2k validated
MESH_FULL_SCALE=1 python -m sim.scenarios.s07_stadium_60k_static  # actual 60k
```

## Run everything end-to-end

```sh
python -m sim.run_all        # all 34 scenarios → results/*.json + summary
python -m sim.make_samples   # sample visualizations → visualizations/samples/
```

## Repository layout

```
mesh/                       # protocol — transport-agnostic
  crypto/                   # Ed25519 / X25519 / sealed-box / msgid
  protocol/                 # node, gossip, dedup, storage, routing, unicast, antiabuse
  transport/                # abstract + simulated Wi-Fi-Aware-like
  adversary/                # 9 attacker subclasses (spec §6.4)
sim/                        # the world the nodes live in
  world.py                  # KDTree-indexed 2D plane
  channel.py                # latency, loss, MAC contention
  mobility.py               # static, random walk, pedestrian, cluster, evac, arrival
  scheduler.py              # discrete-event (ADR 002)
  metrics.py                # spec §8 metrics rollup
  visualize.py              # 5 chart types (spec §9)
  battery.py                # per-node energy proxy
  harness.py                # Lab.build() — one-call scenario setup
  scenarios/                # 34 scenarios, one file each
scenarios/                  # YAML configs (currently scenario-internal)
tests/                      # 153 tests: unit + property + scenario
docs/
  decisions/                # ADRs 001–004
  profiling/                # 1k-node run report
  findings.md               # what we learned
  known_limitations.md      # documented design tradeoffs
  DEV_PLAN.md               # build plan (Phases 0–18)
results/                    # JSON metrics per scenario (gitignored)
visualizations/             # PNG/GIF outputs; samples/ are committed
```

## Project status

All 34 spec-required scenarios pass. Protocol-core coverage 89%
(spec target: ≥80%). Determinism is verified per-scenario via seeded
RNG and property tests.

Built per the 18-phase plan in `docs/DEV_PLAN.md`, bottom-up
(crypto → transport → simulator → node/gossip → metrics → scenarios).
