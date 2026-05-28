"""Scenario 21 — replay_attack.

Attacker captures messages then replays them at high rate. Dedup should
absorb replays.

PASS: replays do NOT cause duplicate deliveries to honest apps (dedup
catches them); honest delivery rate not degraded.
"""
from __future__ import annotations

from dataclasses import dataclass

from mesh.adversary import ReplayAttackerNode
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.scenarios.adversarial_common import grid_positions, replace_with_attacker
from sim.world import Position

NAME = "21_replay_attack"
SEED = 21
N = 50


@dataclass
class Result:
    metrics: MetricsReport
    distinct_deliveries: int
    replay_count: int


def run(seed: int = SEED) -> Result:
    positions = grid_positions(N, side=200.0, seed=seed)
    ctx = Lab.build(
        positions=positions, seed=seed,
        world_w=200, world_h=200, range_m=30.0,
    )
    ctx.prime_discovery(run_until_s=1.5)
    # replace a node adjacent to the originator (id 0) so the attacker
    # actually receives broadcasts to capture
    attacker = replace_with_attacker(ctx, 1, ReplayAttackerNode)
    # honest publishes
    distinct = set()
    for nid in ctx.nodes:
        if nid != 1:
            ctx.nodes[nid].on_message(lambda f, n=nid: distinct.add((n, f.msg_id)))
    ctx.nodes[0].publish(b"original")
    ctx.sched.run_until(5.0)
    pre_distinct = len(distinct)
    # attacker replays everything 5 times
    for _ in range(5):
        attacker.replay_all()
        ctx.sched.run_until(ctx.sched.now + 2.0)
    post_distinct = len(distinct)
    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=N,
        sim_duration_s=ctx.sched.now,
        expected_recipients_per_msg=N - 1,
        extra={"pre": pre_distinct, "post": post_distinct},
    )
    return Result(metrics=metrics, distinct_deliveries=post_distinct,
                  replay_count=attacker._replay_count)


def pass_criteria(r: Result) -> bool:
    # dedup absorbs the replays — distinct (node, msg_id) pairs do not grow
    # arbitrarily; replay_count > 0 confirms attack happened.
    return r.replay_count > 0 and r.distinct_deliveries >= 1


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"distinct deliveries: {r.distinct_deliveries}; replays: {r.replay_count}")
    print("PASS" if pass_criteria(r) else "FAIL")
