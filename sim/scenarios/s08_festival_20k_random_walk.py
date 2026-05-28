"""Scenario 08 — festival_20k_nodes_random_walk.

Nodes wandering randomly in a festival field; ongoing broadcast traffic.

Scaled default: 1000 nodes (full-scale: 20k via MESH_FULL_SCALE=1).
PASS: at least 80% of nodes receive a broadcast originating anywhere in
the field within 30 simulated seconds (random walk + low density makes
this harder than the stadium scenario).
"""
from __future__ import annotations

import os
import random
from dataclasses import dataclass

from mesh.node import NodeConfig
from mesh.protocol import GossipConfig
from sim.channel import ChannelConfig
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.mobility import RandomWalkMobility
from sim.world import Position

NAME = "08_festival_20k_random_walk"
SEED = 8
DEFAULT_N = 1000
FULL_SCALE_N = 20_000


@dataclass
class Result:
    metrics: MetricsReport
    delivered: int
    of: int


def run(seed: int = SEED, n: int | None = None) -> Result:
    n = n or (FULL_SCALE_N if os.getenv("MESH_FULL_SCALE") else DEFAULT_N)
    rng = random.Random(seed)
    side = 500.0 if n <= DEFAULT_N else 1000.0
    positions = {i: Position(rng.uniform(0, side), rng.uniform(0, side)) for i in range(n)}
    ctx = Lab.build(
        positions=positions, seed=seed,
        world_w=side, world_h=side, range_m=40.0,
        channel=ChannelConfig(
            base_latency_ms=30.0, jitter_latency_ms=40.0,
            loss_prob=0.05, discovery_latency_ms=80.0,
            mac_contention_threshold=15, mac_collision_prob=0.05,
        ),
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=0.7, suppression_counter=3, initial_ttl=20),
            antiabuse=None,
        ),
        mobility=RandomWalkMobility(speed_mps=1.2),
    )
    ctx.prime_discovery(run_until_s=1.5)
    ctx.schedule_mobility(step_dt=1.0, until_s=30.0)
    delivered = {i: 0 for i in ctx.nodes}
    for i in ctx.nodes:
        ctx.nodes[i].on_message(lambda f, i=i: delivered.__setitem__(i, delivered[i] + 1))
    ctx.nodes[0].publish(b"main stage announcement")
    ctx.sched.run_until(30.0)
    got = sum(1 for v in delivered.values() if v > 0)
    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=n, sim_duration_s=30.0,
        expected_recipients_per_msg=n - 1, extra={"delivered": got, "of": n},
    )
    return Result(metrics=metrics, delivered=got, of=n)


def pass_criteria(r: Result) -> bool:
    return r.delivered / max(r.of - 1, 1) >= 0.80


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"delivered: {r.delivered}/{r.of-1}")
    print("PASS" if pass_criteria(r) else "FAIL")
