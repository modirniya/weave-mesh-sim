"""Scenario 24 — mixed_adversary.

Combined attack: 2% sybil + 1% spammer + 2% blackhole = 5% bad actors.
Measure honest delivery degradation.

PASS: honest delivery rate >= 60%.
"""
from __future__ import annotations

from dataclasses import dataclass

from mesh.adversary import BlackHoleNode, SpammerNode, SybilAttacker
from mesh.node import NodeConfig
from mesh.protocol import GossipConfig
from mesh.protocol.antiabuse import AntiAbuseConfig, RateLimitConfig
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.scenarios.adversarial_common import grid_positions, replace_with_attacker
from sim.world import Position

NAME = "24_mixed_adversary"
SEED = 24
N_HONEST = 200


@dataclass
class Result:
    metrics: MetricsReport
    delivered: int
    of: int


def run(seed: int = SEED) -> Result:
    positions = grid_positions(N_HONEST, side=250.0, seed=seed)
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
    # Convert some honest nodes to blackholes (2%)
    bh_ids = [50, 80, 120, 160]
    for bid in bh_ids:
        replace_with_attacker(ctx, bid, BlackHoleNode)
    # Convert some to spammers (1%)
    spammer_ids = [10, 70]
    for sid in spammer_ids:
        sp = replace_with_attacker(ctx, sid, SpammerNode, rate_hz=80.0, payload=b"S")
        sp.start(until_s=20.0)
    # Add sybil identities (2%)
    sybil = SybilAttacker(operator_seed=b"\xcc\xcc")
    sybil.spawn(n=4, starting_id=10000, world=ctx.world,
                position_of=lambda i: Position(125 + i * 3, 125),
                channel=ctx.channel, sched=ctx.sched, log=ctx.log)
    for t in ctx.transports.values():
        t.neighbors()
    ctx.sched.run_until(2.0)
    honest_ids = [nid for nid in ctx.nodes if nid not in set(bh_ids + spammer_ids) and nid < 10000]
    delivered = {nid: 0 for nid in honest_ids}
    for nid in honest_ids:
        ctx.nodes[nid].on_message(lambda f, n=nid: delivered.__setitem__(n, delivered[n] + 1))
    ctx.nodes[0].publish(b"honest")
    ctx.sched.run_until(20.0)
    got = sum(1 for v in delivered.values() if v > 0)
    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=len(ctx.nodes),
        sim_duration_s=20.0, expected_recipients_per_msg=len(honest_ids) - 1,
        extra={"delivered_honest": got, "of_honest": len(honest_ids)},
    )
    return Result(metrics=metrics, delivered=got, of=len(honest_ids))


def pass_criteria(r: Result) -> bool:
    return r.delivered / max(r.of - 1, 1) >= 0.60


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"delivered: {r.delivered}/{r.of-1}")
    print("PASS" if pass_criteria(r) else "FAIL")
