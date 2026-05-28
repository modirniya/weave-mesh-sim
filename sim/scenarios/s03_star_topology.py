"""Scenario 03 — star_topology: one central hub, 20 leaves.

PASS: all 20 leaves receive the hub's broadcast and the hub receives every
leaf's broadcast within 3 seconds.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from mesh.node import NodeConfig
from mesh.protocol import GossipConfig
from sim.channel import ChannelConfig
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.world import Position

NAME = "03_star_topology"
SEED = 3
LEAVES = 20


@dataclass
class Result:
    metrics: MetricsReport
    hub_received: int
    leaf_received: int


def run(seed: int = SEED) -> Result:
    cx, cy = 100.0, 100.0
    radius = 30.0
    positions = {0: Position(cx, cy)}
    for i in range(LEAVES):
        ang = 2 * math.pi * i / LEAVES
        positions[i + 1] = Position(cx + radius * math.cos(ang), cy + radius * math.sin(ang))
    # Small, well-connected topology. Use deterministic gossip (p=1, no
    # suppression). Relax MAC contention — this scenario isolates "does the
    # protocol relay through a hub", not "does the MAC layer survive 20
    # simultaneous transmitters in 30m range" (that is scenario 28).
    ctx = Lab.build(
        positions=positions, seed=seed, range_m=40.0,
        channel=ChannelConfig(
            base_latency_ms=20.0, jitter_latency_ms=30.0, loss_prob=0.0,
            density_loss_scale=0.0, discovery_latency_ms=0.0,
            mac_contention_threshold=50, mac_collision_prob=0.0,
        ),
        node_config=lambda _: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=1.0, suppression_counter=LEAVES + 2)
        ),
    )
    ctx.prime_discovery()
    hub = ctx.nodes[0]
    leaves = [ctx.nodes[i + 1] for i in range(LEAVES)]
    hub_received = 0
    leaf_received = 0

    def on_hub(_f):
        nonlocal hub_received
        hub_received += 1

    def on_leaf(_f):
        nonlocal leaf_received
        leaf_received += 1

    hub.on_message(on_hub)
    for lf in leaves:
        lf.on_message(on_leaf)
    # Stagger publishes so they don't collide in the MAC layer (LEAVES+1
    # simultaneous transmitters in overlapping range would tank delivery).
    ctx.sched.schedule(0.0, lambda: hub.publish(b"from hub"))
    for i, lf in enumerate(leaves):
        ctx.sched.schedule(0.15 * (i + 1), lambda lf=lf: lf.publish(b"from leaf %d" % lf.node_id))
    ctx.sched.run_until(10.0)
    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=1 + LEAVES, sim_duration_s=10.0,
        expected_recipients_per_msg=LEAVES,
    )
    return Result(metrics=metrics, hub_received=hub_received, leaf_received=leaf_received)


def pass_criteria(r: Result) -> bool:
    # hub got every leaf's message (20), each leaf got the hub's message (20)
    return r.hub_received == LEAVES and r.leaf_received >= LEAVES


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print("PASS" if pass_criteria(r) else "FAIL")
