"""Scenario 04 — disconnected_partitions.

Two clusters far apart. Verify the protocol does not crash, no messages
cross between clusters, and inside each cluster delivery is 100%.

PASS: no exceptions; cluster-A broadcast reaches only cluster-A nodes;
cluster-B broadcast reaches only cluster-B nodes.
"""
from __future__ import annotations

from dataclasses import dataclass

from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.world import Position

NAME = "04_disconnected_partitions"
SEED = 4


@dataclass
class Result:
    metrics: MetricsReport
    a_recv_a: int
    a_recv_b: int
    b_recv_a: int
    b_recv_b: int


def run(seed: int = SEED) -> Result:
    # cluster A: nodes 1..4 around (50, 50); cluster B: nodes 5..8 around (450, 50)
    positions = {
        1: Position(40, 50), 2: Position(60, 50), 3: Position(50, 40), 4: Position(50, 60),
        5: Position(440, 50), 6: Position(460, 50), 7: Position(450, 40), 8: Position(450, 60),
    }
    ctx = Lab.build(positions=positions, seed=seed, world_w=500, world_h=200, range_m=30.0)
    ctx.prime_discovery()
    a_ids = {1, 2, 3, 4}
    b_ids = {5, 6, 7, 8}
    counts = {"a_recv_a": 0, "a_recv_b": 0, "b_recv_a": 0, "b_recv_b": 0}

    def mk_handler(nid: int):
        def h(f):
            if nid in a_ids:
                if f.payload == b"A":
                    counts["a_recv_a"] += 1
                elif f.payload == b"B":
                    counts["a_recv_b"] += 1
            else:
                if f.payload == b"A":
                    counts["b_recv_a"] += 1
                elif f.payload == b"B":
                    counts["b_recv_b"] += 1
        return h

    for nid, node in ctx.nodes.items():
        node.on_message(mk_handler(nid))
    ctx.nodes[1].publish(b"A")
    ctx.nodes[5].publish(b"B")
    ctx.sched.run_until(3.0)
    metrics = collect(ctx.log, scenario=NAME, seed=seed, nodes=8, sim_duration_s=3.0)
    return Result(
        metrics=metrics,
        a_recv_a=counts["a_recv_a"],
        a_recv_b=counts["a_recv_b"],
        b_recv_a=counts["b_recv_a"],
        b_recv_b=counts["b_recv_b"],
    )


def pass_criteria(r: Result) -> bool:
    return (
        r.a_recv_a == 3 and r.b_recv_b == 3  # cluster-internal delivery
        and r.a_recv_b == 0 and r.b_recv_a == 0  # no cross
    )


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print("PASS" if pass_criteria(r) else "FAIL")
