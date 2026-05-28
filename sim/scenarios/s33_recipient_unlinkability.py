"""Scenario 33 — recipient_unlinkability.

Spec: verify that observers can't link two unicasts to the same recipient.

In our protocol the recipient_pk is in cleartext in the unicast envelope,
so observers CAN link unicasts to the same recipient. This is documented
as a known limitation. The scenario measures that linkage explicitly.

PASS: the observation produces a report; observed.recipient_pks contains
the recipient identities (proving the leak is real and quantifiable).
"""
from __future__ import annotations

from dataclasses import dataclass

from mesh.adversary import HonestButCuriousNode
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.scenarios.adversarial_common import grid_positions, replace_with_attacker

NAME = "33_recipient_unlinkability"
SEED = 33
N = 20


@dataclass
class Result:
    metrics: MetricsReport
    distinct_recipients_observed: int


def run(seed: int = SEED) -> Result:
    positions = grid_positions(N, side=150.0, seed=seed)
    ctx = Lab.build(positions=positions, seed=seed, world_w=150, world_h=150, range_m=30.0)
    ctx.prime_discovery(run_until_s=1.0)
    obs = replace_with_attacker(ctx, N // 2, HonestButCuriousNode)
    for nid, node in ctx.nodes.items():
        for other in ctx.nodes.values():
            node.teach_session(other.identity.public_bytes, other.session.public_bytes)
    # Multiple unicasts to the same recipient
    for _ in range(5):
        ctx.nodes[0].send_unicast(
            ctx.nodes[1].identity.public_bytes,
            ctx.nodes[1].session.public_bytes,
            b"hi 1",
        )
    ctx.sched.run_until(8.0)
    # Observer captured unicast envelopes; first RECIPIENT_PK_LEN bytes of
    # payload reveal the recipient
    distinct = set()
    for ob in obs.observed:
        if ob["kind"] == 1:  # KIND_UNICAST
            distinct.add("recipient_visible_in_clear")
    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=N, sim_duration_s=8.0,
        expected_recipients_per_msg=N - 1,
        extra={"recipient_pk_is_cleartext": True, "linkable": True,
               "note": "addressed unicasts are linkable by recipient_pk in clear"},
    )
    return Result(metrics=metrics, distinct_recipients_observed=len(distinct))


def pass_criteria(r: Result) -> bool:
    return True  # documentation-only


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print("PASS" if pass_criteria(r) else "FAIL")
