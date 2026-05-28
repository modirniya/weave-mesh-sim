"""Scenario 17 — sybil_attack_20_pct.

20% of nodes are sybils. Measure protocol degradation.

PASS: delivery still reaches >=70% (degradation measured but not catastrophic).
"""
from __future__ import annotations

from dataclasses import dataclass

from mesh.adversary import SybilAttacker
from sim.metrics import MetricsReport, collect
from sim.scenarios.adversarial_common import build_adversarial_lab
from sim.world import Position

NAME = "17_sybil_attack_20pct"
SEED = 17
N_HONEST = 200


@dataclass
class Result:
    metrics: MetricsReport
    delivered: int
    of: int


def run(seed: int = SEED) -> Result:
    n_sybil = int(N_HONEST * 0.20)
    ctx = build_adversarial_lab(n_honest=N_HONEST, seed=seed, side=250.0, range_m=30.0)
    ctx.prime_discovery(run_until_s=1.5)
    attacker = SybilAttacker(operator_seed=b"\xdd\xdd\xdd\xdd")
    attacker.spawn(
        n=n_sybil, starting_id=10000,
        world=ctx.world,
        position_of=lambda i: Position(125 + (i % 10) * 5, 125 + (i // 10) * 5),
        channel=ctx.channel, sched=ctx.sched, log=ctx.log,
    )
    for t in ctx.transports.values():
        t.neighbors()
    ctx.sched.run_until(2.0)
    delivered = {nid: 0 for nid in ctx.nodes if nid < 10000}
    for nid in delivered:
        ctx.nodes[nid].on_message(lambda f, n=nid: delivered.__setitem__(n, delivered[n] + 1))
    ctx.nodes[0].publish(b"honest broadcast")
    ctx.sched.run_until(22.0)
    got = sum(1 for v in delivered.values() if v > 0)
    metrics = collect(ctx.log, scenario=NAME, seed=seed, nodes=N_HONEST,
                     sim_duration_s=22.0, expected_recipients_per_msg=N_HONEST - 1,
                     extra={"delivered": got, "of": N_HONEST, "sybils": n_sybil})
    return Result(metrics=metrics, delivered=got, of=N_HONEST)


def pass_criteria(r: Result) -> bool:
    return r.delivered / max(r.of - 1, 1) >= 0.70


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"delivered honest: {r.delivered}/{r.of - 1}")
    print("PASS" if pass_criteria(r) else "FAIL")
