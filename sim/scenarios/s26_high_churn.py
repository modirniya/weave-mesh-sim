"""Scenario 26 — high_churn: nodes join and leave every 30 seconds.

PASS: no crash; protocol continues to operate during repeated churn.
A broadcast issued at the steady state reaches >=50% of currently-present
nodes.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from mesh.crypto import Identity
from mesh.node import Node, NodeConfig
from mesh.protocol import GossipConfig
from mesh.transport import SimulatedTransport
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.scenarios.adversarial_common import grid_positions
from sim.world import Position

NAME = "26_high_churn"
SEED = 26
N_BASE = 100


@dataclass
class Result:
    metrics: MetricsReport
    delivered: int
    present: int


def run(seed: int = SEED) -> Result:
    rng = random.Random(seed)
    positions = grid_positions(N_BASE, side=200.0, seed=seed)
    ctx = Lab.build(positions=positions, seed=seed, world_w=200, world_h=200, range_m=30.0,
                    node_config=lambda nid: NodeConfig(
                        gossip=GossipConfig(rebroadcast_probability=0.75, suppression_counter=3, initial_ttl=20),
                        antiabuse=None,
                    ))
    ctx.prime_discovery(run_until_s=1.0)
    next_new_id = [N_BASE]

    def churn():
        # leave one random node, then join a new one at random position
        if not ctx.nodes:
            return
        leaving = rng.choice([i for i in ctx.nodes if i != 0])
        ctx.world.remove_node(leaving)
        ctx.nodes.pop(leaving, None)
        # add a new node
        nid = next_new_id[0]; next_new_id[0] += 1
        ctx.world.add_node(nid, Position(rng.uniform(0, 200), rng.uniform(0, 200)))
        t = SimulatedTransport(nid, ctx.world, ctx.channel, ctx.sched)
        ctx.transports[nid] = t
        ctx.nodes[nid] = Node(nid, Identity.generate((nid*7).to_bytes(32, "big")), t,
                              config=NodeConfig(antiabuse=None,
                                                gossip=GossipConfig(rebroadcast_probability=0.75, suppression_counter=3, initial_ttl=20)),
                              event_log=ctx.log, time_source=lambda s=ctx.sched: s.now)
        ctx.sched.schedule(30.0, churn)

    ctx.sched.schedule(30.0, churn)
    ctx.sched.run_until(120.0)
    # re-prime discovery, then publish
    for t in ctx.transports.values():
        t.neighbors()
    ctx.sched.run_until(121.0)
    delivered = {i: 0 for i in ctx.nodes}
    for i in ctx.nodes:
        ctx.nodes[i].on_message(lambda f, i=i: delivered.__setitem__(i, delivered[i] + 1))
    ctx.nodes[0].publish(b"churn test")
    ctx.sched.run_until(140.0)
    got = sum(1 for v in delivered.values() if v > 0)
    present = len(ctx.nodes)
    metrics = collect(ctx.log, scenario=NAME, seed=seed, nodes=present, sim_duration_s=140.0,
                     expected_recipients_per_msg=present - 1, extra={"delivered": got, "present": present})
    return Result(metrics=metrics, delivered=got, present=present)


def pass_criteria(r: Result) -> bool:
    return r.delivered / max(r.present - 1, 1) >= 0.50


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"delivered: {r.delivered}/{r.present-1}")
    print("PASS" if pass_criteria(r) else "FAIL")
