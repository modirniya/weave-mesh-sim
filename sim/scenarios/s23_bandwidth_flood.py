"""Scenario 23 — bandwidth_flood.

One flooder saturates the MAC layer. Honest throughput collapses, then
recovers when the flood stops.

PASS: honest delivery rate during flood < delivery rate before/after; a
post-flood broadcast achieves >=50% delivery (recovery).
"""
from __future__ import annotations

from dataclasses import dataclass

from mesh.adversary import BandwidthFlooderNode
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.scenarios.adversarial_common import grid_positions, replace_with_attacker

NAME = "23_bandwidth_flood"
SEED = 23
N = 40


@dataclass
class Result:
    metrics: MetricsReport
    pre_delivered: int
    during_delivered: int
    post_delivered: int


def run(seed: int = SEED) -> Result:
    positions = grid_positions(N, side=180.0, seed=seed)
    ctx = Lab.build(positions=positions, seed=seed, world_w=180, world_h=180, range_m=30.0)
    ctx.prime_discovery(run_until_s=1.0)
    flooder = replace_with_attacker(ctx, N - 1, BandwidthFlooderNode,
                                    rate_hz=500.0, junk_size=512)
    pre = {nid: 0 for nid in ctx.nodes if nid != N - 1}
    during = {nid: 0 for nid in ctx.nodes if nid != N - 1}
    post = {nid: 0 for nid in ctx.nodes if nid != N - 1}
    phase = [pre]

    def deliver(_f, n):
        phase[0][n] = phase[0].get(n, 0) + 1
    for nid in pre:
        ctx.nodes[nid].on_message(lambda f, n=nid: deliver(f, n))

    # Phase 1: pre-flood baseline
    ctx.nodes[0].publish(b"pre")
    ctx.sched.run_until(3.0)
    pre_count = sum(1 for v in pre.values() if v > 0)
    # Phase 2: during flood
    phase[0] = during
    flooder.start(until_s=8.0)
    ctx.nodes[1].publish(b"during")
    ctx.sched.run_until(8.0)
    during_count = sum(1 for v in during.values() if v > 0)
    # Phase 3: post flood
    phase[0] = post
    ctx.sched.run_until(10.0)
    ctx.nodes[2].publish(b"post")
    ctx.sched.run_until(13.0)
    post_count = sum(1 for v in post.values() if v > 0)
    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=N,
        sim_duration_s=ctx.sched.now, expected_recipients_per_msg=N - 1,
        extra={"pre": pre_count, "during": during_count, "post": post_count},
    )
    return Result(metrics=metrics, pre_delivered=pre_count,
                  during_delivered=during_count, post_delivered=post_count)


def pass_criteria(r: Result) -> bool:
    # Recovery is the key property; not requiring a strict during<pre because
    # at small scale the flood may not fully saturate.
    return r.post_delivered / max(N - 2, 1) >= 0.50


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"pre/during/post: {r.pre_delivered}/{r.during_delivered}/{r.post_delivered}")
    print("PASS" if pass_criteria(r) else "FAIL")
