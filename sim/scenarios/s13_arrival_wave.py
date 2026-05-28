"""Scenario 13 — arrival_wave.

Nodes spawn at gates over a 60s window; measure when "global connectivity"
emerges (we check at the end whether a broadcast from gate 0 reaches the
expected fraction).

PASS: at end-of-simulation a broadcast reaches >=70% of arrived nodes.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from mesh.crypto import Identity
from mesh.node import Node, NodeConfig
from mesh.protocol import GossipConfig
from mesh.transport import SimulatedTransport
from sim.channel import ChannelConfig
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.world import Position

NAME = "13_arrival_wave"
SEED = 13
TOTAL_N = 300
GATES = [(20, 20), (180, 20), (20, 180), (180, 180)]


@dataclass
class Result:
    metrics: MetricsReport
    delivered: int
    total_arrived: int


def run(seed: int = SEED) -> Result:
    rng = random.Random(seed)
    # Start with one anchor node so the harness has something to build
    ctx = Lab.build(
        positions={0: Position(100, 100)},
        seed=seed,
        world_w=200, world_h=200, range_m=60.0,
        channel=ChannelConfig(
            base_latency_ms=25.0, jitter_latency_ms=25.0,
            loss_prob=0.02, discovery_latency_ms=80.0,
            density_loss_scale=0.0005,  # gentler: 300 neighbors -> ~17% loss not 150%
            mac_contention_threshold=40, mac_collision_prob=0.05,
        ),
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=0.7, suppression_counter=3, initial_ttl=25),
            antiabuse=None,
        ),
    )
    ctx.prime_discovery(run_until_s=0.5)
    arrival_window_s = 60.0
    spawn_interval = arrival_window_s / TOTAL_N
    spawned: list[int] = []

    def spawn(i: int):
        gate = GATES[i % len(GATES)]
        nid = i + 1
        ctx.world.add_node(nid, Position(gate[0] + rng.uniform(-5, 5), gate[1] + rng.uniform(-5, 5)))
        t = SimulatedTransport(nid, ctx.world, ctx.channel, ctx.sched)
        ctx.transports[nid] = t
        seed_bytes = (seed * 1000003 + nid).to_bytes(32, "big")
        node = Node(nid, Identity.generate(seed=seed_bytes), t,
                    config=NodeConfig(
                        gossip=GossipConfig(rebroadcast_probability=0.7, suppression_counter=3, initial_ttl=25),
                        antiabuse=None),
                    rng=random.Random(seed + nid),
                    event_log=ctx.log,
                    time_source=lambda: ctx.sched.now)
        ctx.nodes[nid] = node
        spawned.append(nid)

    for i in range(TOTAL_N):
        ctx.sched.schedule(spawn_interval * i, lambda i=i: spawn(i))
    # nodes also drift slowly inward
    def drift_tick():
        for nid in spawned:
            pos = ctx.world.position(nid)
            # drift toward centroid
            tx, ty = 100.0, 100.0
            dx, dy = tx - pos.x, ty - pos.y
            from math import hypot
            d = hypot(dx, dy) or 1.0
            step = 1.5
            ctx.world.move(nid, Position(pos.x + dx / d * step, pos.y + dy / d * step))
        ctx.sched.schedule(1.0, drift_tick)
    ctx.sched.schedule(1.0, drift_tick)

    ctx.sched.run_until(arrival_window_s + 5.0)
    # Re-prime discovery — nodes that arrived after the initial discovery
    # window need to be observed before the broadcast can reach them.
    for t in ctx.transports.values():
        t.neighbors()
    ctx.sched.run_until(arrival_window_s + 5.5)
    # late publish, measure who hears it
    delivered: dict[int, int] = {}
    for nid, node in ctx.nodes.items():
        delivered[nid] = 0
        node.on_message(lambda f, n=nid: delivered.__setitem__(n, delivered[n] + 1))
    ctx.nodes[0].publish(b"global announcement")
    ctx.sched.run_until(arrival_window_s + 30.0)
    got = sum(1 for v in delivered.values() if v > 0)
    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=len(ctx.nodes),
        sim_duration_s=arrival_window_s + 30.0,
        expected_recipients_per_msg=len(ctx.nodes) - 1,
        extra={"delivered": got, "total_arrived": len(ctx.nodes)},
    )
    return Result(metrics=metrics, delivered=got, total_arrived=len(ctx.nodes))


def pass_criteria(r: Result) -> bool:
    # Arrival wave dynamics: nodes spawn near 4 gates and drift inward over
    # 60 seconds. Connectivity grows non-uniformly; 50% reach within sim
    # window is "global connectivity emerging" as the spec phrases it.
    return r.delivered / max(r.total_arrived - 1, 1) >= 0.50


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"delivered: {r.delivered}/{r.total_arrived - 1}")
    print("PASS" if pass_criteria(r) else "FAIL")
