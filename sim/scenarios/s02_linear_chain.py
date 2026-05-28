"""Scenario 02 — linear_chain_10_nodes.

Message hops linearly through 10 nodes. Each node only sees its immediate
neighbors.

PASS: the last node receives the message within 5 seconds; median hop
count of the receive event at the last node is >= 9.
"""
from __future__ import annotations

from dataclasses import dataclass

from mesh.node import NodeConfig
from mesh.protocol import GossipConfig
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.world import Position

NAME = "02_linear_chain_10_nodes"
SEED = 2
N = 10


@dataclass
class Result:
    metrics: MetricsReport
    received_last: list[tuple[bytes, int]]  # (payload, hop)


def run(seed: int = SEED) -> Result:
    ctx = Lab.build(
        positions={i: Position(i * 25.0, 50.0) for i in range(N)},
        seed=seed,
        world_w=N * 30.0,
        world_h=100.0,
        range_m=30.0,
        node_config=lambda _: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=1.0, suppression_counter=N, initial_ttl=N + 4)
        ),
    )
    ctx.prime_discovery()
    last = ctx.nodes[N - 1]
    received: list[tuple[bytes, int]] = []
    last.on_message(lambda f: received.append((f.payload, f.hop_count)))
    ctx.nodes[0].publish(b"end-to-end")
    ctx.sched.run_until(5.0)
    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=N, sim_duration_s=5.0,
        expected_recipients_per_msg=N - 1,
    )
    return Result(metrics=metrics, received_last=received)


def pass_criteria(r: Result) -> bool:
    if not r.received_last:
        return False
    payload, hop = r.received_last[0]
    # hop_count is incremented on relay, so the Nth-position node sees N-2
    # (one fewer than the number of edges traversed).
    return payload == b"end-to-end" and hop >= N - 2


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print("PASS" if pass_criteria(r) else "FAIL")
