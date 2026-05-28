# mesh-sim

Standalone simulation framework for a peer-to-peer mesh networking protocol
designed for large in-person gatherings (stadiums, festivals, protests,
disaster zones). **No mobile, no real radios, no servers** — everything is
laptop-runnable Python. See `mesh-network-simulation-spec.md` for the
authoritative spec and `docs/DEV_PLAN.md` for the build plan.

## Setup

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Run tests

```sh
pytest                       # everything
pytest -m "not slow"         # skip large scenarios
pytest --cov=mesh --cov=sim  # with coverage
```

## Run a scenario

```sh
python -m sim.scenarios.s01_two_nodes_in_range
```

## Layout

```
mesh/        # protocol — transport-agnostic
sim/         # world, channel, scheduler, mobility, metrics, viz, scenarios
scenarios/   # YAML configs for scenarios
tests/       # pytest
docs/        # design + decisions
```
