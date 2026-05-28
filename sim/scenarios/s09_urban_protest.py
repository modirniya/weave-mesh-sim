"""Scenario 09 — urban_protest_10k_nodes.

10k nodes along a 2km march route with directed movement.

Scaled default: 800 nodes / 1km route (full-scale via MESH_FULL_SCALE=1).
PASS: at least 70% of nodes receive a broadcast within 60s simulated.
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
from sim.mobility import PedestrianFlowMobility
from sim.world import Position

NAME = "09_urban_protest_10k"
SEED = 9
DEFAULT_N = 800
FULL_SCALE_N = 10_000


@dataclass
class Result:
    metrics: MetricsReport
    delivered: int
    of: int


def run(seed: int = SEED, n: int | None = None) -> Result:
    n = n or (FULL_SCALE_N if os.getenv("MESH_FULL_SCALE") else DEFAULT_N)
    rng = random.Random(seed)
    route_len = 1000.0 if n <= DEFAULT_N else 2000.0
    width = 30.0
    positions = {
        i: Position(rng.uniform(0, route_len), rng.uniform(0, width))
        for i in range(n)
    }
    ctx = Lab.build(
        positions=positions, seed=seed,
        world_w=route_len, world_h=200.0, range_m=35.0,
        channel=ChannelConfig(
            base_latency_ms=30.0, jitter_latency_ms=30.0,
            loss_prob=0.05, discovery_latency_ms=80.0,
            mac_contention_threshold=18, mac_collision_prob=0.05,
        ),
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=0.7, suppression_counter=3, initial_ttl=40),
            antiabuse=None,
        ),
        mobility=PedestrianFlowMobility(target_x=route_len, target_y=15.0, speed_mps=1.2),
    )
    ctx.prime_discovery(run_until_s=1.5)
    ctx.schedule_mobility(step_dt=2.0, until_s=60.0)
    delivered = {i: 0 for i in ctx.nodes}
    for i in ctx.nodes:
        ctx.nodes[i].on_message(lambda f, i=i: delivered.__setitem__(i, delivered[i] + 1))
    ctx.nodes[0].publish(b"march left at 5th st")
    ctx.sched.run_until(60.0)
    got = sum(1 for v in delivered.values() if v > 0)
    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=n, sim_duration_s=60.0,
        expected_recipients_per_msg=n - 1, extra={"delivered": got, "of": n},
    )
    return Result(metrics=metrics, delivered=got, of=n)


def pass_criteria(r: Result) -> bool:
    return r.delivered / max(r.of - 1, 1) >= 0.70


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"delivered: {r.delivered}/{r.of-1}")
    print("PASS" if pass_criteria(r) else "FAIL")
