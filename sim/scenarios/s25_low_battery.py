"""Scenario 25 — low_battery_nodes.

30% of nodes have <10% battery and refuse to relay. Measure delivery
degradation.

PASS: delivery rate >=50% (degraded but not zero — alternate paths exist).
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from mesh.node import NodeConfig
from mesh.protocol import GossipConfig
from sim.battery import BatteryConfig
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.scenarios.adversarial_common import grid_positions

NAME = "25_low_battery"
SEED = 25
N = 200


@dataclass
class Result:
    metrics: MetricsReport
    delivered: int


def run(seed: int = SEED) -> Result:
    rng = random.Random(seed)
    positions = grid_positions(N, side=200.0, seed=seed)
    low_bat = set(rng.sample(range(N), int(N * 0.3)))
    ctx = Lab.build(
        positions=positions, seed=seed, world_w=200, world_h=200, range_m=30.0,
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=0.8, suppression_counter=3, initial_ttl=25),
            antiabuse=None,
            battery=BatteryConfig(initial=0.05 if nid in low_bat else 1.0),
            low_battery_threshold=0.10,
        ),
    )
    ctx.prime_discovery(run_until_s=1.5)
    delivered = {i: 0 for i in ctx.nodes}
    for i in ctx.nodes:
        ctx.nodes[i].on_message(lambda f, i=i: delivered.__setitem__(i, delivered[i] + 1))
    ctx.nodes[0].publish(b"low battery test")
    ctx.sched.run_until(15.0)
    got = sum(1 for v in delivered.values() if v > 0)
    metrics = collect(ctx.log, scenario=NAME, seed=seed, nodes=N, sim_duration_s=15.0,
                     expected_recipients_per_msg=N - 1, extra={"delivered": got, "low_bat_count": len(low_bat)})
    return Result(metrics=metrics, delivered=got)


def pass_criteria(r: Result) -> bool:
    return r.delivered / (N - 1) >= 0.50


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"delivered: {r.delivered}/{N-1}")
    print("PASS" if pass_criteria(r) else "FAIL")
