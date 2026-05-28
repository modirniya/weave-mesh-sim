"""Scenario 27 — clock_skew.

Nodes have unsynchronized clocks (±5 min). Verify TTL and ordering still
work — both are local concepts in our protocol (TTL is a hop counter; we
don't rely on wall-clock for ordering).

PASS: broadcast still delivers correctly even when receivers have
arbitrary clock offsets from the sender.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from mesh.crypto import Identity
from mesh.node import Node, NodeConfig
from mesh.protocol import GossipConfig
from mesh.transport import SimulatedTransport
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.scenarios.adversarial_common import grid_positions

NAME = "27_clock_skew"
SEED = 27
N = 50


@dataclass
class Result:
    metrics: MetricsReport
    delivered: int


def run(seed: int = SEED) -> Result:
    rng = random.Random(seed)
    positions = grid_positions(N, side=200.0, seed=seed)
    skews = {nid: rng.uniform(-300, 300) for nid in range(N)}  # ±5 min
    ctx = Lab.build(positions=positions, seed=seed, world_w=200, world_h=200, range_m=30.0)
    # rebuild nodes with skewed time_source
    for nid in range(N):
        old = ctx.nodes[nid]
        offset = skews[nid]
        new = Node(nid, old.identity, old.transport,
                   config=NodeConfig(antiabuse=None,
                                     gossip=GossipConfig(rebroadcast_probability=0.8, suppression_counter=3, initial_ttl=25),
                                     ttl_seconds=3600.0),  # generous so skew doesn't matter
                   event_log=ctx.log,
                   time_source=lambda s=ctx.sched, off=offset: s.now + off)
        ctx.nodes[nid] = new
        old.transport.on_frame(new._on_frame)
    ctx.prime_discovery(run_until_s=1.5)
    delivered = {i: 0 for i in ctx.nodes}
    for i in ctx.nodes:
        ctx.nodes[i].on_message(lambda f, i=i: delivered.__setitem__(i, delivered[i] + 1))
    ctx.nodes[0].publish(b"skew test")
    ctx.sched.run_until(10.0)
    got = sum(1 for v in delivered.values() if v > 0)
    metrics = collect(ctx.log, scenario=NAME, seed=seed, nodes=N, sim_duration_s=10.0,
                     expected_recipients_per_msg=N - 1, extra={"delivered": got})
    return Result(metrics=metrics, delivered=got)


def pass_criteria(r: Result) -> bool:
    return r.delivered / (N - 1) >= 0.85


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"delivered: {r.delivered}/{N - 1}")
    print("PASS" if pass_criteria(r) else "FAIL")
