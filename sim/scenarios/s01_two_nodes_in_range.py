"""Scenario 01 — two_nodes_in_range.

Single message delivery between two nodes.

PASS: recipient receives exactly one copy of the published payload within
2 seconds simulated time.
"""
from __future__ import annotations

from dataclasses import dataclass

from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.world import Position

NAME = "01_two_nodes_in_range"
SEED = 1


@dataclass
class Result:
    metrics: MetricsReport
    received: list[bytes]


def run(seed: int = SEED) -> Result:
    ctx = Lab.build(
        positions={1: Position(0, 0), 2: Position(20, 0)},
        seed=seed,
        range_m=50.0,
    )
    ctx.prime_discovery()
    received: list[bytes] = []
    ctx.nodes[2].on_message(lambda f: received.append(f.payload))
    ctx.nodes[1].publish(b"hello, neighbor")
    ctx.sched.run_until(2.0)
    metrics = collect(
        ctx.log,
        scenario=NAME,
        seed=seed,
        nodes=2,
        sim_duration_s=2.0,
        expected_recipients_per_msg=1,
    )
    return Result(metrics=metrics, received=received)


def pass_criteria(r: Result) -> bool:
    return r.received == [b"hello, neighbor"] and r.metrics.mean_delivery_rate == 1.0


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    ok = pass_criteria(r)
    print(f"\nPASS" if ok else "\nFAIL")
    raise SystemExit(0 if ok else 1)
