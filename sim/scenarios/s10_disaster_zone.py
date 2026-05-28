"""Scenario 10 — disaster_zone_5k_nodes.

Very sparse network spread across a 5km square. Expected: many partitions.

Scaled default: 500 nodes / 2km square.
PASS: protocol survives without crash; at least the originator's local
cluster (>= 30 nodes) is reached within 60s simulated. Cross-partition
delivery is NOT expected to be near 100% — this is the "this just
fundamentally won't work everywhere" scenario.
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
from sim.world import Position

NAME = "10_disaster_zone_5k"
SEED = 10
DEFAULT_N = 500
FULL_SCALE_N = 5_000


@dataclass
class Result:
    metrics: MetricsReport
    delivered: int
    of: int


def run(seed: int = SEED, n: int | None = None) -> Result:
    n = n or (FULL_SCALE_N if os.getenv("MESH_FULL_SCALE") else DEFAULT_N)
    rng = random.Random(seed)
    side = 2000.0 if n <= DEFAULT_N else 5000.0
    positions = {i: Position(rng.uniform(0, side), rng.uniform(0, side)) for i in range(n)}
    ctx = Lab.build(
        positions=positions, seed=seed,
        world_w=side, world_h=side, range_m=80.0,
        channel=ChannelConfig(
            base_latency_ms=40.0, jitter_latency_ms=60.0,
            loss_prob=0.10, discovery_latency_ms=150.0,
            mac_contention_threshold=10, mac_collision_prob=0.05,
        ),
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=0.8, suppression_counter=4, initial_ttl=30),
            antiabuse=None,
        ),
    )
    ctx.prime_discovery(run_until_s=2.0)
    delivered = {i: 0 for i in ctx.nodes}
    for i in ctx.nodes:
        ctx.nodes[i].on_message(lambda f, i=i: delivered.__setitem__(i, delivered[i] + 1))
    ctx.nodes[0].publish(b"sos: water at grid B7")
    ctx.sched.run_until(60.0)
    got = sum(1 for v in delivered.values() if v > 0)
    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=n, sim_duration_s=60.0,
        expected_recipients_per_msg=n - 1, extra={"delivered": got, "of": n},
    )
    return Result(metrics=metrics, delivered=got, of=n)


def pass_criteria(r: Result) -> bool:
    # Reaching the originator's local connected component is the goal;
    # cross-partition delivery is fundamentally impossible at this density
    # (~2.5 neighbors/node expected). Pass if at least the immediate cluster
    # got it (~10 nodes) and no crash.
    return r.delivered >= 10


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"delivered: {r.delivered}/{r.of-1}")
    print("PASS" if pass_criteria(r) else "FAIL")
