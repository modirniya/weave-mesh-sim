# ADR 002 — Discrete-event scheduler, custom heap-based

**Status:** accepted (Phase 3)

## Context
Spec §14 leaves the scheduler choice open: discrete-event vs. fixed-timestep;
`simpy` vs. `asyncio` vs. custom. The simulator targets up to ~60k nodes on a
laptop; events must be deterministic for a given seed.

## Decision
**Custom heap-based discrete-event scheduler** in `sim/scheduler.py`.

Rationale:
- *Discrete-event* over fixed-timestep: most simulated wall-time is idle
  (nodes wait for neighbors); stepping every Δt would waste cycles.
- *Custom* over `simpy`: removes a dependency, and the surface we need is
  trivial (priority queue + `schedule(delay, fn)`). `simpy`'s generator-based
  coroutines add no value and complicate debugging.
- *Custom* over `asyncio`: `asyncio` is wall-clock driven; we need fully
  decoupled simulated time. Hacking a virtual time loop on top of `asyncio`
  is a known pitfall.
- Determinism: insertion-order tie-break (`itertools.count()` seq number)
  guarantees that equal-time events always fire in the same order.

## Consequences
+ Trivial to reason about, fast, no third-party magic.
+ Same seed -> identical event log (verified by tests).
- We re-implement basic features simpy provides (resource pools, processes);
  fine because the simulator does not need them.

## Alternatives
**simpy**: pleasant API but introduces generator-based control flow that is
hard to step through, and tie-breaking between simultaneous events is not
trivially deterministic without extra care.

**asyncio**: not a fit for virtual time.
