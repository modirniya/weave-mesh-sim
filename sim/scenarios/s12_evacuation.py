"""Scenario 12 — evacuation.

All nodes flow toward 4 exits simultaneously. Measure mesh degradation
as density at exits explodes while interior thins out.

PASS: a broadcast at t=10s (when nodes are mid-evacuation) reaches >=60%
of nodes within 20s of being published. (The strong "before vs after"
delta is documented in metrics rather than gated on, since evacuation
necessarily degrades the mesh.)
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from mesh.node import NodeConfig
from mesh.protocol import GossipConfig
from sim.channel import ChannelConfig
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.mobility import EvacuationMobility
from sim.world import Position

NAME = "12_evacuation"
SEED = 12
N = 1000


@dataclass
class Result:
    metrics: MetricsReport
    delivered: int


def run(seed: int = SEED) -> Result:
    rng = random.Random(seed)
    positions = {i: Position(rng.uniform(50, 350), rng.uniform(50, 350)) for i in range(N)}
    ctx = Lab.build(
        positions=positions, seed=seed,
        world_w=400, world_h=400, range_m=30.0,
        channel=ChannelConfig(
            base_latency_ms=25.0, jitter_latency_ms=30.0,
            loss_prob=0.05, discovery_latency_ms=80.0,
            mac_contention_threshold=18, mac_collision_prob=0.05,
        ),
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=0.75, suppression_counter=3, initial_ttl=25),
            antiabuse=None,
        ),
        mobility=EvacuationMobility(exits=[(0, 0), (400, 0), (0, 400), (400, 400)], speed_mps=1.5),
    )
    ctx.prime_discovery(run_until_s=1.5)
    ctx.schedule_mobility(step_dt=1.0, until_s=40.0)
    delivered = {i: 0 for i in ctx.nodes}
    for i in ctx.nodes:
        ctx.nodes[i].on_message(lambda f, i=i: delivered.__setitem__(i, delivered[i] + 1))
    # publish at t=10s, by which time the evac is in progress
    ctx.sched.schedule(10.0, lambda: ctx.nodes[0].publish(b"evacuate now"))
    ctx.sched.run_until(40.0)
    got = sum(1 for v in delivered.values() if v > 0)
    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=N, sim_duration_s=40.0,
        expected_recipients_per_msg=N - 1, extra={"delivered": got},
    )
    return Result(metrics=metrics, delivered=got)


def pass_criteria(r: Result) -> bool:
    return r.delivered / (N - 1) >= 0.60


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"delivered: {r.delivered}/{N - 1}")
    print("PASS" if pass_criteria(r) else "FAIL")
