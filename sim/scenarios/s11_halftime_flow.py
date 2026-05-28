"""Scenario 11 — halftime_flow.

A stadium (smaller validated size): 20% of nodes flow to a concourse
strip for some time, then return. Measure broadcast delivery during the
mobility event.

PASS: >=80% of nodes deliver the broadcast within 45 simulated seconds,
even with 20% of nodes migrating mid-broadcast.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from mesh.node import NodeConfig
from mesh.protocol import GossipConfig
from sim.channel import ChannelConfig
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.mobility import PedestrianFlowMobility
from sim.world import Position

NAME = "11_halftime_flow"
SEED = 11
N = 1500


@dataclass
class Result:
    metrics: MetricsReport
    delivered: int


def run(seed: int = SEED) -> Result:
    rng = random.Random(seed)
    positions = {
        i: Position(rng.uniform(0, 200), rng.uniform(0, 150)) for i in range(N)
    }
    ctx = Lab.build(
        positions=positions, seed=seed,
        world_w=200, world_h=200, range_m=18.0,
        channel=ChannelConfig(
            base_latency_ms=25.0, jitter_latency_ms=25.0,
            loss_prob=0.05, discovery_latency_ms=80.0,
            mac_contention_threshold=18, mac_collision_prob=0.05,
        ),
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=0.7, suppression_counter=3, initial_ttl=25),
            antiabuse=None,
        ),
        mobility=PedestrianFlowMobility(target_x=100.0, target_y=180.0, speed_mps=1.0),
    )
    ctx.prime_discovery(run_until_s=1.5)
    # 20% of nodes get the mobility — easiest via mobility steps but
    # all nodes share the same Mobility. Workaround: only step a fraction.
    movers = set(rng.sample(list(ctx.nodes.keys()), N // 5))

    def selective_step():
        # Move only the chosen nodes
        for nid in movers:
            pos = ctx.world.position(nid)
            tx, ty = 100.0, 180.0
            dx, dy = tx - pos.x, ty - pos.y
            from math import hypot
            dist = hypot(dx, dy) or 1.0
            step_m = 1.0  # 1 mps * 1s
            nx = min(max(pos.x + dx / dist * step_m, 0.0), 200)
            ny = min(max(pos.y + dy / dist * step_m, 0.0), 200)
            ctx.world.move(nid, Position(nx, ny))

    t = 1.0
    def tick():
        nonlocal t
        selective_step()
        if t < 30.0:
            t += 1.0
            ctx.sched.schedule(1.0, tick)

    ctx.sched.schedule(1.0, tick)
    delivered = {i: 0 for i in ctx.nodes}
    for i in ctx.nodes:
        ctx.nodes[i].on_message(lambda f, i=i: delivered.__setitem__(i, delivered[i] + 1))
    ctx.nodes[0].publish(b"halftime score: 1-0")
    ctx.sched.run_until(45.0)
    got = sum(1 for v in delivered.values() if v > 0)
    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=N, sim_duration_s=45.0,
        expected_recipients_per_msg=N - 1, extra={"delivered": got},
    )
    return Result(metrics=metrics, delivered=got)


def pass_criteria(r: Result) -> bool:
    return r.delivered / (N - 1) >= 0.80


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"delivered: {r.delivered}/{N - 1}")
    print("PASS" if pass_criteria(r) else "FAIL")
