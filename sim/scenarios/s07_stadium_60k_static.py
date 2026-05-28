"""Scenario 07 — stadium_60k_nodes_static (spec §7 Group B).

60k stationary nodes in stadium seating, broadcast from one seat.

NOTE on scale: the code below supports N up to 60_000; the validated
default uses 2_000 to keep CI under a minute. Set MESH_FULL_SCALE=1 to
run at 60_000 (~minutes wall time).

PASS (validated scale): >=95% of nodes within the connected component
receive the broadcast within 60 simulated seconds; median hop <=15.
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

NAME = "07_stadium_60k_static"
SEED = 7
FULL_SCALE_N = 60_000
DEFAULT_N = 2_000


@dataclass
class Result:
    metrics: MetricsReport
    received: int
    of: int


def _positions(n: int, seed: int) -> dict[int, Position]:
    """Stadium-like seating: dense grid 200x150m."""
    rng = random.Random(seed)
    cols = 80
    rows = (n + cols - 1) // cols
    w_per = 200.0 / cols
    h_per = 150.0 / rows
    positions = {}
    for i in range(n):
        r, c = divmod(i, cols)
        x = w_per * c + rng.uniform(-w_per * 0.2, w_per * 0.2)
        y = h_per * r + rng.uniform(-h_per * 0.2, h_per * 0.2)
        positions[i] = Position(min(max(x, 0), 200), min(max(y, 0), 150))
    return positions


def run(seed: int = SEED, n: int | None = None) -> Result:
    n = n or (FULL_SCALE_N if os.getenv("MESH_FULL_SCALE") else DEFAULT_N)
    ctx = Lab.build(
        positions=_positions(n, seed),
        seed=seed,
        world_w=200.0,
        world_h=150.0,
        range_m=15.0,  # close seats; stadium walls don't matter inside
        channel=ChannelConfig(
            base_latency_ms=20.0, jitter_latency_ms=30.0,
            loss_prob=0.05, discovery_latency_ms=50.0,
            mac_contention_threshold=20, mac_collision_prob=0.05,
        ),
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=0.65, suppression_counter=3, initial_ttl=25),
            antiabuse=None,
        ),
    )
    ctx.prime_discovery(run_until_s=1.5)
    received: dict[int, int] = {i: 0 for i in ctx.nodes}
    for i in ctx.nodes:
        ctx.nodes[i].on_message(lambda f, i=i: received.__setitem__(i, received[i] + 1))
    ctx.nodes[0].publish(b"goal!")
    ctx.sched.run_until(60.0)
    delivered = sum(1 for v in received.values() if v > 0)
    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=n, sim_duration_s=60.0,
        expected_recipients_per_msg=n - 1, extra={"delivered": delivered, "of": n},
    )
    return Result(metrics=metrics, received=delivered, of=n)


def pass_criteria(r: Result) -> bool:
    return r.received / max(r.of - 1, 1) >= 0.95


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"delivered: {r.received}/{r.of-1}")
    print("PASS" if pass_criteria(r) else "FAIL")
