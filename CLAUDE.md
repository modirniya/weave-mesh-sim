# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Status

**v1.1-hardened.** All 34 spec scenarios + 6 Path A additions (S35–S40)
passing. Read **`ARCHITECTURE.md`** first for orientation,
**`CONTRIBUTING.md`** for change recipes, **`docs/findings.md`** for the
service contract. The spec at `mesh-network-simulation-spec.md` is
the original brief; what was built and learned is documented in `docs/`.

## Before you change X, read Y

| If you're going to… | Read first |
|---------------------|-----------|
| Add a scenario | `CONTRIBUTING.md` § "How to add a scenario" |
| Add an adversary | `CONTRIBUTING.md` § "How to add a new adversary" |
| Change gossip / channel / scheduler defaults | `CONTRIBUTING.md` § "What invalidates the findings" |
| Add or rename an event kind | `CONTRIBUTING.md` § "How to add a new event kind", `mesh/protocol/event_schema.py` |
| Modify the wire format | `tests/test_parse_fuzz.py`, then `mesh/protocol/message.py` |
| Change a routing strategy | `docs/decisions/004-routing-strategy-default.md` |
| Start the Kotlin port | `docs/determinism.md` § "What the Kotlin port should mirror" |

## What this project is

A **standalone, laptop-runnable simulation** of a peer-to-peer mesh networking protocol for large in-person gatherings (stadiums, festivals, protests, disaster zones). The protocol supports public broadcast (gossip) and private unicast (encrypted, routed). The deliverable is a **research-grade simulation codebase, not a product** — the goal is to prove the protocol works (or find where it breaks) before any real-world implementation.

## What this project is NOT

These are explicitly out of scope — do not introduce them:
- Android / Kotlin / Java / Gradle, Flutter / Dart / iOS / React Native
- Any UI or mobile app (CLI + matplotlib is the only "frontend")
- Real Wi-Fi Aware API calls or hardware — Wi-Fi Aware is *modeled* as an abstract medium
- Backend servers, cloud, REST APIs, push notifications
- Production deployment, signing, packaging

## Tech stack

- **Python 3.11+** is the default. Allowed deps: `numpy`, `scipy`, `networkx`, `matplotlib`, `cryptography` (real crypto, not toy), `pytest`, `simpy` or a custom discrete-event scheduler, `rich`, `pyyaml`.
- A switch to another language (e.g., Rust for 50k+ node performance) requires a written tradeoff in `docs/LANGUAGE_DECISION.md` first.

## Architecture (strict layering)

Lower layers must know nothing of higher layers. Respect the dependency direction:

```
Test Harness / Scenario Runner          (orchestrates simulations)
  └─ Simulator (World, Mobility, Channel)   (physics + topology)
       └─ Transport Interface (abstract)    (contract)
            └─ Protocol Core                (routing, gossip, storage, crypto)
                 └─ Node                    (state machine, message handlers)
```

Key consequence: `mesh/node.py` and `mesh/protocol/` must be **transport-agnostic**. The simulated Wi-Fi-Aware-like transport lives behind `mesh/transport/base.py`. A future real-radio transport should drop in without touching protocol code.

## Required modules (high-level map)

- `mesh/` — protocol code, transport-agnostic
  - `node.py`, `crypto/`, `protocol/` (routing, gossip, dedup, TTL, storage, vector clocks), `transport/base.py`, `transport/simulated.py`
- `sim/` — the world the nodes live in
  - `world.py`, `mobility.py`, `channel.py`, `metrics.py`, `visualize.py`, `scenarios/`
- `scenarios/` — YAML configs (separate from `sim/scenarios/` Python runners)
- `tests/` — pytest invariants on the protocol core
- `docs/decisions/` — short ADRs for non-obvious choices

## Development workflow (non-negotiable per spec §10)

1. **Build bottom-up.** Order: crypto → transport → single-node → simulator harness → scenarios. Do not stub the top of the stack.
2. **Test-first for the protocol core.** Every protocol invariant gets a pytest test before scenarios are layered on.
3. **One scenario at a time.** Implement scenario N, verify it passes, commit, then move to N+1. Do not stub multiple scenarios in parallel.
4. **Profile before scaling.** Profile a 1k-node run and document hot spots before attempting 60k-node scenarios.
5. **Determinism is a hard requirement.** Every scenario takes a random seed and must produce identical results on re-run. Flaky tests are bugs, not features.
6. **No silent failures.** Every dropped message, failed delivery, or protocol violation must be logged.
7. **Document non-obvious choices** in `docs/decisions/NNN-title.md` (ADR-style) — e.g., gradient routing vs. AODV, asyncio vs. simpy vs. custom event loop.

## Scenarios are acceptance tests, not examples

The spec defines **34 required scenarios** across 6 groups (baseline correctness, scale, mobility/partition healing, adversarial, edge cases, privacy/security). Each scenario file must:

1. Set a random seed
2. Construct world + channel + nodes + bad actors
3. Run to completion or fixed duration
4. Emit metrics (JSON + human-readable)
5. Declare **explicit pass/fail criteria in the scenario file itself**

The project is not "done" until all 34 scenarios run and either pass their criteria or have a documented failure explanation in `docs/findings.md`.

## Crypto must be real

Use the `cryptography` library (or equivalent). Ed25519 identity keys, X25519 ephemeral session keys, Noise-protocol-style or sealed-box encryption for unicast, signed-but-not-encrypted broadcasts, content-addressed message IDs. **No toy crypto, ever** — even in tests. Proof-of-work difficulty can be near-zero for tests, but the mechanism must exist.

## Open questions left for the implementer (spec §14)

Decide and document each in `docs/decisions/` before implementing:
- Discrete-event vs. fixed-timestep simulation (discrete-event recommended for large N)
- `asyncio` vs. `simpy` vs. custom event loop
- Wi-Fi Aware data-path setup cost vs. discovery message cost modeling
- Default gossip parameters (rebroadcast probability, counter threshold) — must be tunable, not hardcoded
- Event-log format and granularity

## Tone (per spec §13)

- **Correctness over cleverness.** Slow, readable, correct beats fast and obscure.
- When uncertain, implement the simpler option first; record the alternative in a decision doc.
- Comment on **why**, not **what**.
- Treat the simulator itself as a product — a bug in the simulator invalidates every result it produces.
