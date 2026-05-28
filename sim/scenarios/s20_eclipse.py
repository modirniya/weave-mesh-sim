"""Scenario 20 — eclipse_attack.

Victim surrounded by attackers refusing to relay only the victim's messages.
Other honest traffic must still flow.

PASS: victim's broadcast does NOT reach outside (eclipsed); non-victim
broadcast DOES reach outside.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from mesh.adversary import EclipseAttackerNode
from mesh.node import NodeConfig
from mesh.protocol import GossipConfig
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.scenarios.adversarial_common import replace_with_attacker
from sim.world import Position

NAME = "20_eclipse_attack"
SEED = 20
RING = 6


@dataclass
class Result:
    metrics: MetricsReport
    victim_outside_received: bool
    other_outside_received: bool


def run(seed: int = SEED) -> Result:
    cx, cy = 100, 100
    positions = {0: Position(cx, cy)}  # victim
    for i in range(RING):
        ang = 2 * math.pi * i / RING
        positions[1 + i] = Position(cx + 20 * math.cos(ang), cy + 20 * math.sin(ang))
    for i in range(RING):
        ang = 2 * math.pi * i / RING + math.pi / RING
        positions[100 + i] = Position(cx + 35 * math.cos(ang), cy + 35 * math.sin(ang))
    # non-victim node, sitting at the ring boundary; can directly chat with
    # ring attackers (which relay non-victim messages, eclipse the victim)
    positions[500] = Position(cx + 25, cy)
    ctx = Lab.build(
        positions=positions, seed=seed,
        world_w=200, world_h=200, range_m=22.0,
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=1.0, suppression_counter=10, initial_ttl=20),
            antiabuse=None,
        ),
    )
    ctx.prime_discovery(run_until_s=1.0)
    victim_pk = ctx.nodes[0].identity.public_bytes
    for i in range(RING):
        att = replace_with_attacker(ctx, 1 + i, EclipseAttackerNode, victims={victim_pk})
    victim_out = [False]
    other_out = [False]
    for i in range(RING):
        ctx.nodes[100 + i].on_message(lambda f: (
            victim_out.__setitem__(0, True) if f.sender_pk == victim_pk
            else other_out.__setitem__(0, True)
        ))
    ctx.nodes[0].publish(b"victim")
    ctx.sched.run_until(5.0)
    ctx.nodes[500].publish(b"non-victim")
    ctx.sched.run_until(10.0)
    metrics = collect(ctx.log, scenario=NAME, seed=seed, nodes=len(ctx.nodes),
                     sim_duration_s=10.0, expected_recipients_per_msg=len(ctx.nodes) - 1,
                     extra={"victim_outside": victim_out[0], "other_outside": other_out[0]})
    return Result(metrics=metrics, victim_outside_received=victim_out[0],
                  other_outside_received=other_out[0])


def pass_criteria(r: Result) -> bool:
    return (not r.victim_outside_received) and r.other_outside_received


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"victim outside: {r.victim_outside_received}; other outside: {r.other_outside_received}")
    print("PASS" if pass_criteria(r) else "FAIL")
