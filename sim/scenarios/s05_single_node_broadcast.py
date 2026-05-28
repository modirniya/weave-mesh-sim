"""Scenario 05 — single_node_broadcast: one node, no peers.

PASS: publish() does not raise; the event log records exactly one publish
event and zero relay events.
"""
from __future__ import annotations

from dataclasses import dataclass

from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.world import Position

NAME = "05_single_node_broadcast"
SEED = 5


@dataclass
class Result:
    metrics: MetricsReport
    publish_events: int
    relay_events: int
    crashed: bool


def run(seed: int = SEED) -> Result:
    ctx = Lab.build(positions={1: Position(100, 100)}, seed=seed)
    ctx.prime_discovery()
    crashed = False
    try:
        ctx.nodes[1].publish(b"alone")
        ctx.sched.run_until(2.0)
    except Exception:
        crashed = True
    pubs = len([e for e in ctx.log if e.kind == "publish"])
    relays = len([e for e in ctx.log if e.kind == "relay"])
    metrics = collect(ctx.log, scenario=NAME, seed=seed, nodes=1, sim_duration_s=2.0)
    return Result(metrics=metrics, publish_events=pubs, relay_events=relays, crashed=crashed)


def pass_criteria(r: Result) -> bool:
    return not r.crashed and r.publish_events == 1 and r.relay_events == 0


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print("PASS" if pass_criteria(r) else "FAIL")
