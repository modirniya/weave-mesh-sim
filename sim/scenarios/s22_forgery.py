"""Scenario 22 — forgery_attack.

Attacker sends mass forged-signature messages. Honest nodes verify and
drop. Measure: zero forged delivery; sig-verify count increases.

PASS: zero forged messages delivered to apps; drop_bad_signature events
proportional to attack volume.
"""
from __future__ import annotations

from dataclasses import dataclass

from mesh.adversary import ForgeryAttackerNode
from mesh.crypto import Identity
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.scenarios.adversarial_common import grid_positions, replace_with_attacker

NAME = "22_forgery_attack"
SEED = 22
N = 30
FORGE_COUNT = 200


@dataclass
class Result:
    metrics: MetricsReport
    forged_delivered: int
    forged_dropped: int


def run(seed: int = SEED) -> Result:
    positions = grid_positions(N, side=200.0, seed=seed)
    ctx = Lab.build(positions=positions, seed=seed, world_w=200, world_h=200, range_m=30.0)
    ctx.prime_discovery(run_until_s=1.5)
    attacker = replace_with_attacker(ctx, N - 1, ForgeryAttackerNode)
    forged_delivered = [0]
    fake_pk = Identity.generate(b"\xaa" * 32).public_bytes
    for nid in ctx.nodes:
        if nid == N - 1:
            continue
        ctx.nodes[nid].on_message(lambda f, _payload=b"FORGED": (
            forged_delivered.__setitem__(0, forged_delivered[0] + 1) if f.payload == b"FORGED" else None
        ))
    for i in range(FORGE_COUNT):
        attacker.emit_forged(claimed_sender_pk=fake_pk, payload=b"FORGED")
        ctx.sched.run_until(0.5 + 0.05 * (i + 1))
    ctx.sched.run_until(ctx.sched.now + 5.0)
    drops = sum(1 for e in ctx.log if e.kind == "drop_bad_signature")
    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=N,
        sim_duration_s=ctx.sched.now, expected_recipients_per_msg=N - 1,
        extra={"forged_delivered": forged_delivered[0], "drops": drops},
    )
    return Result(metrics=metrics, forged_delivered=forged_delivered[0], forged_dropped=drops)


def pass_criteria(r: Result) -> bool:
    # Forgeries must NEVER reach the app, and drop count should be at least
    # half the emit count (some are absorbed at first hop dedup).
    return r.forged_delivered == 0 and r.forged_dropped >= FORGE_COUNT // 2


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"forged delivered: {r.forged_delivered} (must be 0); drops: {r.forged_dropped}")
    print("PASS" if pass_criteria(r) else "FAIL")
