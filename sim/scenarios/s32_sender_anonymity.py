"""Scenario 32 — sender_anonymity.

Spec asks: verify intermediate relayers cannot determine original sender
"where the protocol claims to". Our protocol does NOT claim sender
anonymity — sender_pk is in cleartext and required for signature verify.
This scenario therefore measures and documents the (lack of) property.

PASS: passes if the observation report is produced. Any caller can read
the leakage in the metrics; this is a documented limitation in findings.
"""
from __future__ import annotations

from dataclasses import dataclass

from mesh.adversary import HonestButCuriousNode
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.scenarios.adversarial_common import grid_positions, replace_with_attacker

NAME = "32_sender_anonymity"
SEED = 32
N = 20


@dataclass
class Result:
    metrics: MetricsReport
    sender_pk_visible: bool


def run(seed: int = SEED) -> Result:
    positions = grid_positions(N, side=150.0, seed=seed)
    ctx = Lab.build(positions=positions, seed=seed, world_w=150, world_h=150, range_m=30.0)
    ctx.prime_discovery(run_until_s=1.0)
    obs = replace_with_attacker(ctx, N // 2, HonestButCuriousNode)
    sender_pk = ctx.nodes[0].identity.public_bytes
    ctx.nodes[0].publish(b"original sender check")
    ctx.sched.run_until(5.0)
    visible = any(ob["sender_pk"] == sender_pk.hex()[:16] for ob in obs.observed)
    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=N, sim_duration_s=5.0,
        expected_recipients_per_msg=N - 1,
        extra={"sender_pk_visible_to_observer": visible,
               "note": "protocol does not claim sender anonymity; leakage is by design"},
    )
    return Result(metrics=metrics, sender_pk_visible=visible)


def pass_criteria(r: Result) -> bool:
    return True  # documentation-only scenario


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"sender_pk visible: {r.sender_pk_visible}")
    print("PASS" if pass_criteria(r) else "FAIL")
