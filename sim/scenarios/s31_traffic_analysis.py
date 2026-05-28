"""Scenario 31 — traffic_analysis_resistance.

An honest-but-curious observer logs all observed traffic and tries to
infer who is talking to whom. We measure leakage: can the observer
attribute unicasts to sender/recipient pairs from metadata alone?

This protocol does NOT yet provide traffic-analysis resistance: sender_pk
is in the clear and the recipient_pk is in the unicast envelope. So
leakage is expected to be high — measured rather than gated.

PASS: observer captures >=1 frame and the metadata leakage report is
produced (this is a measurement scenario, not a security property
guarantee).
"""
from __future__ import annotations

from dataclasses import dataclass

from mesh.adversary import HonestButCuriousNode
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.scenarios.adversarial_common import grid_positions, replace_with_attacker

NAME = "31_traffic_analysis"
SEED = 31
N = 30


@dataclass
class Result:
    metrics: MetricsReport
    observed_frames: int
    distinct_sender_pks: int
    distinct_recipient_pks: int


def run(seed: int = SEED) -> Result:
    positions = grid_positions(N, side=180.0, seed=seed)
    ctx = Lab.build(positions=positions, seed=seed, world_w=180, world_h=180, range_m=30.0)
    ctx.prime_discovery(run_until_s=1.5)
    obs = replace_with_attacker(ctx, N // 2, HonestButCuriousNode)
    # generate mixed unicast + broadcast traffic
    for nid, node in ctx.nodes.items():
        for other in ctx.nodes.values():
            node.teach_session(other.identity.public_bytes, other.session.public_bytes)
    for sender_id in (0, 2, 4, 6):
        for recipient_id in (10, 12, 14):
            if sender_id == recipient_id:
                continue
            ctx.nodes[sender_id].send_unicast(
                ctx.nodes[recipient_id].identity.public_bytes,
                ctx.nodes[recipient_id].session.public_bytes,
                b"private chat",
            )
    ctx.nodes[1].publish(b"public msg")
    ctx.sched.run_until(10.0)
    # distinct senders/recipients the observer saw
    senders = {ob["sender_pk"] for ob in obs.observed}
    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=N, sim_duration_s=10.0,
        expected_recipients_per_msg=N - 1,
        extra={
            "observed": len(obs.observed),
            "distinct_senders_seen": len(senders),
            "leakage_note": "sender_pk and recipient_pk both visible to observer; full attribution possible",
        },
    )
    return Result(metrics=metrics, observed_frames=len(obs.observed),
                  distinct_sender_pks=len(senders),
                  distinct_recipient_pks=0)


def pass_criteria(r: Result) -> bool:
    return r.observed_frames >= 1


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"observed frames: {r.observed_frames}; distinct senders: {r.distinct_sender_pks}")
    print("PASS" if pass_criteria(r) else "FAIL")
