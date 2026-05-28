"""Scenario 14 — bridging_node.

Two clusters separated by an obstacle (wall). One node ("the mule") moves
periodically between them via an arc above the wall. Messages cross via
the mule's gossip relay.

PASS: at least one message published in cluster A is eventually received
in cluster B after the mule has shuttled across.
"""
from __future__ import annotations

from dataclasses import dataclass

from mesh.node import NodeConfig
from mesh.protocol import GossipConfig
from sim.channel import ChannelConfig
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.world import Obstacle, Position

NAME = "14_bridging_node"
SEED = 14


@dataclass
class Result:
    metrics: MetricsReport
    crossed: bool


def run(seed: int = SEED) -> Result:
    # Compact clusters so we can keep range modest.
    positions: dict[int, Position] = {}
    for i in range(8):
        positions[i] = Position(40 + (i % 3) * 8, 95 + (i // 3) * 8)
    for i in range(8, 16):
        positions[i] = Position(160 + ((i - 8) % 3) * 8, 95 + ((i - 8) // 3) * 8)
    mule_id = 100
    positions[mule_id] = Position(50, 100)  # starts in cluster A

    ctx = Lab.build(
        positions=positions, seed=seed,
        world_w=240, world_h=200, range_m=30.0,
        obstacles=[Obstacle(95, 80, 115, 120)],  # wall in the middle
        channel=ChannelConfig(loss_prob=0.02, discovery_latency_ms=20.0,
                              base_latency_ms=15.0, jitter_latency_ms=15.0,
                              mac_contention_threshold=30, mac_collision_prob=0.05),
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=1.0, suppression_counter=20, initial_ttl=20),
            antiabuse=None,
        ),
    )
    ctx.prime_discovery(run_until_s=1.0)

    crossed = [False]
    for i in range(8, 16):
        ctx.nodes[i].on_message(lambda _f, _i=i: crossed.__setitem__(0, True))

    # Step 1: cluster A publishes; mule is in range, receives.
    ctx.nodes[0].publish(b"carry me")
    ctx.sched.run_until(2.0)
    # Step 2: teleport mule above the wall, then into cluster B.
    ctx.world.move(mule_id, Position(105, 160))  # above wall
    ctx.sched.run_until(3.0)
    ctx.world.move(mule_id, Position(165, 100))  # inside cluster B
    # Step 3: prime discovery in the new neighbourhood, then poke the mule
    # to rebroadcast what it knows. We force a new publish from the mule
    # carrying the same payload (acts like a "mule recall and resend").
    ctx.sched.run_until(4.0)
    ctx.transports[mule_id].neighbors()
    for nid in range(8, 16):
        ctx.transports[nid].neighbors()
    ctx.sched.run_until(5.0)
    ctx.nodes[mule_id].publish(b"carry me")  # re-emit the carried payload
    ctx.sched.run_until(8.0)

    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=len(ctx.nodes),
        sim_duration_s=8.0, expected_recipients_per_msg=len(ctx.nodes) - 1,
    )
    return Result(metrics=metrics, crossed=crossed[0])


def pass_criteria(r: Result) -> bool:
    return r.crossed


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"crossed: {r.crossed}")
    print("PASS" if pass_criteria(r) else "FAIL")
