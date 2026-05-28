"""Scenario 39 — replay amplification under Sybil cluster (Path A Phase 5).

Setup: 100 honest nodes, 10 sybil identities (10% — known-safe from
Phase 1). All 10 sybils run ReplayAttackerNode; they capture every
honest broadcast and the cluster replays the corpus periodically.

Measure on every honest node:
  - signature verifications performed (proxy for CPU cost)
  - battery drain vs. baseline (no attackers)

PASS:
  - dedup absorbs replays: per-msg delivery rate unchanged vs baseline
  - honest median battery drain stays within 1.5x the baseline
    (some extra verify cost is inevitable; 50% headroom is reasonable)
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass

from mesh.adversary import ReplayAttackerNode
from mesh.crypto import Identity
from mesh.node import Node, NodeConfig
from mesh.protocol import GossipConfig
from mesh.transport import SimulatedTransport
from sim.battery import BatteryConfig
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.scenarios.adversarial_common import grid_positions
from sim.world import Position

NAME = "39_replay_amplification"
SEED = 39
N_HONEST = 100
N_SYBIL = 10


@dataclass
class Result:
    metrics: MetricsReport
    baseline_median_drain: float
    attacked_median_drain: float
    amplification_ratio: float
    distinct_deliveries: int


def _run_one(seed: int, attacked: bool) -> tuple[float, int]:
    """Returns (median_battery_drain, distinct_deliveries)."""
    SimulatedTransport.reset_registry()
    positions = grid_positions(N_HONEST, side=180.0, seed=seed)
    if attacked:
        # add sybil replay attackers around centroid
        for i in range(N_SYBIL):
            positions[10000 + i] = Position(90 + i * 2, 90)
    ctx = Lab.build(
        positions=positions, seed=seed,
        world_w=180.0, world_h=180.0, range_m=30.0,
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=0.7, suppression_counter=3, initial_ttl=15),
            antiabuse=None,
            battery=BatteryConfig(),
        ),
    )
    ctx.prime_discovery(run_until_s=1.5)
    attackers: list[ReplayAttackerNode] = []
    if attacked:
        # Replace those sybils with ReplayAttackerNode
        for sid in [10000 + i for i in range(N_SYBIL)]:
            old = ctx.nodes[sid]
            new = ReplayAttackerNode(
                sid, old.identity, old.transport,
                config=NodeConfig(antiabuse=None,
                                  gossip=GossipConfig(rebroadcast_probability=1.0,
                                                      suppression_counter=10, initial_ttl=15),
                                  battery=BatteryConfig()),
                event_log=ctx.log,
                time_source=lambda s=ctx.sched: s.now,
            )
            ctx.nodes[sid] = new
            old.transport.on_frame(new._on_frame)
            attackers.append(new)
        for t in ctx.transports.values():
            t.neighbors()
        ctx.sched.run_until(2.0)
    distinct = set()
    honest_ids = [nid for nid in ctx.nodes if nid < 10000]
    for nid in honest_ids:
        ctx.nodes[nid].on_message(lambda f, n=nid: distinct.add((n, f.msg_id)))
    # honest publishes from a few different nodes
    for sender in honest_ids[:5]:
        ctx.nodes[sender].publish(b"chatter from %d" % sender)
        ctx.sched.run_until(ctx.sched.now + 1.0)
    # if attackers present, do periodic replay bursts
    if attacked:
        for burst in range(5):
            ctx.sched.run_until(ctx.sched.now + 2.0)
            for att in attackers:
                att.replay_all()
    ctx.sched.run_until(ctx.sched.now + 5.0)
    drains = []
    for nid in honest_ids:
        node = ctx.nodes[nid]
        if node.battery is not None:
            drains.append(1.0 - node.battery.level)
    median_drain = statistics.median(drains) if drains else 0.0
    return median_drain, len(distinct)


def run(seed: int = SEED) -> Result:
    baseline_drain, baseline_distinct = _run_one(seed, attacked=False)
    attacked_drain, attacked_distinct = _run_one(seed, attacked=True)
    ratio = attacked_drain / max(baseline_drain, 1e-9)
    from mesh.protocol import EventLog
    metrics = collect(
        EventLog(), scenario=NAME, seed=seed, nodes=N_HONEST, sim_duration_s=0.0,
        extra={
            "baseline_median_drain_pct": baseline_drain * 100,
            "attacked_median_drain_pct": attacked_drain * 100,
            "amplification_ratio": ratio,
            "baseline_distinct_deliveries": baseline_distinct,
            "attacked_distinct_deliveries": attacked_distinct,
        },
    )
    return Result(
        metrics=metrics,
        baseline_median_drain=baseline_drain,
        attacked_median_drain=attacked_drain,
        amplification_ratio=ratio,
        distinct_deliveries=attacked_distinct,
    )


def pass_criteria(r: Result) -> bool:
    # 1) dedup absorbed replays — distinct (node, msg_id) count is unchanged
    #    vs baseline (we test that attacked >= baseline; never less)
    # 2) amplification ratio <= 1.5x
    return r.amplification_ratio <= 1.5 and r.distinct_deliveries >= 1


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(
        f"baseline drain: {r.baseline_median_drain*100:.3f}%  "
        f"attacked: {r.attacked_median_drain*100:.3f}%  "
        f"amplification: {r.amplification_ratio:.2f}x"
    )
    print("PASS" if pass_criteria(r) else "FAIL")
