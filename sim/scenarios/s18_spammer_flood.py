"""Scenario 18 — spammer_flood.

5 spammers each at 100 msgs/sec. Honest delivery rate measured. With
rate-limiting enabled, expect spammer messages dropped at peers.

PASS: honest broadcast still delivers to >=70% of honest nodes.
"""
from __future__ import annotations

from dataclasses import dataclass

from mesh.adversary import SpammerNode
from mesh.node import NodeConfig
from mesh.protocol import GossipConfig
from mesh.protocol.antiabuse import AntiAbuseConfig, RateLimitConfig
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.scenarios.adversarial_common import grid_positions, replace_with_attacker
from sim.world import Position

NAME = "18_spammer_flood"
SEED = 18
N_HONEST = 200
N_SPAMMERS = 5


@dataclass
class Result:
    metrics: MetricsReport
    delivered: int
    of: int


def run(seed: int = SEED) -> Result:
    positions = grid_positions(N_HONEST + N_SPAMMERS, side=250.0, seed=seed)
    ctx = Lab.build(
        positions=positions, seed=seed,
        world_w=250, world_h=250, range_m=30.0,
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=0.75, suppression_counter=3, initial_ttl=20),
            antiabuse=AntiAbuseConfig(
                rate_limit=RateLimitConfig(max_msgs_per_minute=30, window_s=60),
                pow=None, reputation=None,
            ),
        ),
    )
    ctx.prime_discovery(run_until_s=1.5)
    # convert last N_SPAMMERS to spammers
    spammer_ids = list(positions.keys())[-N_SPAMMERS:]
    spammers = [
        replace_with_attacker(ctx, sid, SpammerNode, rate_hz=100.0, payload=b"SPAM")
        for sid in spammer_ids
    ]
    for sp in spammers:
        sp.start(until_s=20.0)
    delivered = {nid: 0 for nid in ctx.nodes if nid not in spammer_ids}
    for nid in delivered:
        ctx.nodes[nid].on_message(lambda f, n=nid: delivered.__setitem__(n, delivered[n] + 1))
    ctx.nodes[0].publish(b"honest!")
    ctx.sched.run_until(22.0)
    got = sum(1 for v in delivered.values() if v > 0)
    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=N_HONEST + N_SPAMMERS,
        sim_duration_s=22.0, expected_recipients_per_msg=N_HONEST - 1,
        extra={"delivered": got, "of": N_HONEST, "spammers": N_SPAMMERS},
    )
    return Result(metrics=metrics, delivered=got, of=N_HONEST)


def pass_criteria(r: Result) -> bool:
    return r.delivered / max(r.of - 1, 1) >= 0.70


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"delivered honest: {r.delivered}/{r.of - 1}")
    print("PASS" if pass_criteria(r) else "FAIL")
