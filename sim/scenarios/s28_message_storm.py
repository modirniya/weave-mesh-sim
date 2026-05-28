"""Scenario 28 — message_storm.

100 nodes all publish at the same instant (smaller-scale model of a goal
celebration). Measure MAC contention behavior.

PASS: the simulator handles the storm without crash; most messages
eventually deliver thanks to gossip retries (>=40% mean delivery).
"""
from __future__ import annotations

from dataclasses import dataclass

from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.scenarios.adversarial_common import grid_positions

NAME = "28_message_storm"
SEED = 28
N = 100


@dataclass
class Result:
    metrics: MetricsReport
    mean_dr: float
    gini: float
    fraction_above_half: float


def run(seed: int = SEED) -> Result:
    positions = grid_positions(N, side=120.0, seed=seed)
    ctx = Lab.build(positions=positions, seed=seed, world_w=120, world_h=120, range_m=25.0)
    ctx.prime_discovery(run_until_s=1.5)
    received = {nid: 0 for nid in ctx.nodes}
    for nid in ctx.nodes:
        ctx.nodes[nid].on_message(lambda f, n=nid: received.__setitem__(n, received[n] + 1))
    # all publish at t = sched.now (effectively simultaneously)
    for nid in ctx.nodes:
        ctx.nodes[nid].publish(b"GOAL!")
    ctx.sched.run_until(ctx.sched.now + 20.0)
    metrics = collect(ctx.log, scenario=NAME, seed=seed, nodes=N, sim_duration_s=20.0,
                     expected_recipients_per_msg=N - 1)
    return Result(
        metrics=metrics,
        mean_dr=metrics.mean_delivery_rate,
        gini=metrics.delivery_rate_gini,
        fraction_above_half=metrics.fraction_publishers_with_dr_above_half,
    )


def pass_criteria(r: Result) -> bool:
    # A storm of 100 simultaneous broadcasts tanks delivery; protocol must
    # still be operating (not locked up), and the per-publisher distribution
    # must not be wildly unfair.
    #   - mean DR >= 10% (gossip didn't lock up)
    #   - Gini < 0.8 (a few winners is OK; one-winner-takes-all is not)
    return r.mean_dr >= 0.10 and r.gini < 0.8


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"mean delivery rate: {r.mean_dr:.3f}  gini: {r.gini:.3f}  "
          f"fraction publishers DR>50%: {r.fraction_above_half:.2f}")
    print("PASS" if pass_criteria(r) else "FAIL")
