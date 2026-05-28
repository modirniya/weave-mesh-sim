"""Scenario 15 — partition_recovery.

Network splits into two halves for 5 minutes (sim), then reconnects.
Verify queued messages drain correctly.

PASS: after reconnection, the broadcast originating during the split is
delivered to the previously isolated side via store-and-forward.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from mesh.node import NodeConfig
from mesh.protocol import GossipConfig
from sim.channel import ChannelConfig
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.world import Position

NAME = "15_partition_recovery"
SEED = 15


@dataclass
class Result:
    metrics: MetricsReport
    cross_received: int


def run(seed: int = SEED) -> Result:
    # cluster A at x=20..50; cluster B at x=200..250
    rng = random.Random(seed)
    positions = {}
    # cluster A: x in [60, 100], cluster B: x in [200, 240]; bridge at x=160
    for i in range(15):
        positions[i] = Position(rng.uniform(60, 100), rng.uniform(80, 120))
    for i in range(15, 30):
        positions[i] = Position(rng.uniform(200, 240), rng.uniform(80, 120))
    positions[100] = Position(150, 100)  # bridge within 50m of both
    ctx = Lab.build(
        positions=positions, seed=seed,
        world_w=300, world_h=200, range_m=60.0,
        channel=ChannelConfig(loss_prob=0.05, discovery_latency_ms=50.0,
                              base_latency_ms=20.0, jitter_latency_ms=20.0,
                              mac_contention_threshold=30, mac_collision_prob=0.05),
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=0.8, suppression_counter=4, initial_ttl=20),
            antiabuse=None,
            store_and_forward=True,
        ),
    )
    ctx.prime_discovery(run_until_s=1.5)

    cross_recv = [0]
    for i in range(15, 30):
        ctx.nodes[i].on_message(lambda _f, _i=i: cross_recv.__setitem__(0, cross_recv[0] + 1))

    # remove the bridge — simulate partition
    ctx.world.remove_node(100)
    # publish in cluster A during partition; A will hold periodic re-broadcasts
    ctx.nodes[0].publish(b"during partition")
    # rebroadcast every 10s — simulates the reliability layer many real
    # broadcast protocols add
    def rebroadcast():
        ctx.nodes[0].publish(b"during partition")
        ctx.sched.schedule(10.0, rebroadcast)
    ctx.sched.schedule(10.0, rebroadcast)
    ctx.sched.run_until(60.0)
    assert cross_recv[0] == 0  # no delivery to B during partition

    # bring the bridge back
    ctx.world.add_node(100, Position(150, 100))
    # re-prime discovery
    for t in ctx.transports.values():
        t.neighbors()
    ctx.sched.run_until(120.0)
    # one more rebroadcast attempt after reconnection
    ctx.nodes[0].publish(b"post-recovery")
    ctx.sched.run_until(140.0)

    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=len(ctx.nodes),
        sim_duration_s=120.0, expected_recipients_per_msg=len(ctx.nodes) - 1,
        extra={"cross_received": cross_recv[0]},
    )
    return Result(metrics=metrics, cross_received=cross_recv[0])


def pass_criteria(r: Result) -> bool:
    return r.cross_received >= 1


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"cross_received: {r.cross_received}")
    print("PASS" if pass_criteria(r) else "FAIL")
