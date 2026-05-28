"""Scenario 30 — cold_start_2_users.

Only 2 protocol-running nodes in a stadium of 60k non-app-users (we
simulate this as: only 2 nodes in the world; the 60k are background
noise that doesn't affect us). Verify they can still communicate.

PASS: 2-node communication works exactly like Group A scenario 01.
"""
from __future__ import annotations

from dataclasses import dataclass

from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.world import Position

NAME = "30_cold_start_2_users"
SEED = 30


@dataclass
class Result:
    metrics: MetricsReport
    received: list[bytes]


def run(seed: int = SEED) -> Result:
    ctx = Lab.build(positions={1: Position(0, 0), 2: Position(20, 0)},
                   seed=seed, world_w=200, world_h=150, range_m=50.0)
    ctx.prime_discovery()
    received: list[bytes] = []
    ctx.nodes[2].on_message(lambda f: received.append(f.payload))
    ctx.nodes[1].publish(b"is anyone there?")
    ctx.sched.run_until(2.0)
    metrics = collect(ctx.log, scenario=NAME, seed=seed, nodes=2, sim_duration_s=2.0,
                     expected_recipients_per_msg=1)
    return Result(metrics=metrics, received=received)


def pass_criteria(r: Result) -> bool:
    return r.received == [b"is anyone there?"]


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print("PASS" if pass_criteria(r) else "FAIL")
