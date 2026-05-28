"""Sybil cliff parameter sweep (Path A Phase 1).

Runs the s17-style scenario across a grid of sybil fractions, with N
seeds per ratio. Identifies the inflection point ("cliff") where mean
honest delivery rate drops below 50%.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from mesh.adversary import SybilAttacker
from mesh.transport import SimulatedTransport
from sim.harness import Lab
from sim.metrics import collect
from sim.scenarios.adversarial_common import grid_positions
from sim.world import Position

# small N for tractable sweep wall time; same protocol behaviour as scale runs
N_HONEST = 150
RATIOS = [0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60]
SEEDS = [101, 202, 303, 404, 505]


@dataclass
class SweepRow:
    ratio: float
    seed: int
    n_sybils: int
    delivered_honest: int
    of_honest: int
    delivery_rate: float
    latency_p99_ms: float
    duplicates: int


def run_one(ratio: float, seed: int) -> SweepRow:
    SimulatedTransport.reset_registry()
    n_sybils = max(0, int(N_HONEST * ratio))
    ctx = Lab.build(
        positions=grid_positions(N_HONEST, side=200.0, seed=seed),
        seed=seed, world_w=200.0, world_h=200.0, range_m=30.0,
    )
    ctx.prime_discovery(run_until_s=1.5)
    if n_sybils:
        SybilAttacker(operator_seed=b"\xdd\xdd").spawn(
            n=n_sybils, starting_id=10000, world=ctx.world,
            position_of=lambda i: Position(100 + (i % 15) * 2, 100 + (i // 15) * 2),
            channel=ctx.channel, sched=ctx.sched, log=ctx.log,
        )
        for t in ctx.transports.values():
            t.neighbors()
        ctx.sched.run_until(2.0)
    delivered = {nid: 0 for nid in ctx.nodes if nid < 10000}
    for nid in delivered:
        ctx.nodes[nid].on_message(lambda f, n=nid: delivered.__setitem__(n, delivered[n] + 1))
    ctx.nodes[0].publish(b"sweep msg")
    ctx.sched.run_until(20.0)
    got = sum(1 for v in delivered.values() if v > 0)
    m = collect(
        ctx.log, scenario="sybil_sweep", seed=seed, nodes=N_HONEST,
        sim_duration_s=20.0, expected_recipients_per_msg=N_HONEST - 1,
    )
    return SweepRow(
        ratio=ratio, seed=seed, n_sybils=n_sybils,
        delivered_honest=got, of_honest=N_HONEST,
        delivery_rate=got / max(N_HONEST - 1, 1),
        latency_p99_ms=m.latency_p99_ms,
        duplicates=m.duplicates_total,
    )


def find_cliff(rows: list[SweepRow], threshold: float = 0.50) -> float | None:
    """Lowest ratio where mean delivery rate drops below `threshold`."""
    by_ratio: dict[float, list[float]] = {}
    for r in rows:
        by_ratio.setdefault(r.ratio, []).append(r.delivery_rate)
    means = sorted((ratio, sum(v) / len(v)) for ratio, v in by_ratio.items())
    for ratio, m in means:
        if m < threshold:
            return ratio
    return None


def main():
    out_dir = Path("results/sweeps")
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[SweepRow] = []
    for ratio in RATIOS:
        for seed in SEEDS:
            row = run_one(ratio, seed)
            rows.append(row)
            print(f"ratio={ratio:0.2f} seed={seed} delivered={row.delivered_honest}/{row.of_honest} ({row.delivery_rate:.3f})")
    cliff = find_cliff(rows)
    out = {
        "scenario": "sybil_cliff_sweep",
        "n_honest": N_HONEST,
        "ratios": RATIOS,
        "seeds": SEEDS,
        "rows": [asdict(r) for r in rows],
        "cliff_ratio_at_50pct_threshold": cliff,
    }
    (out_dir / "sybil_cliff.json").write_text(json.dumps(out, indent=2))
    print(f"\ncliff (50% threshold): {cliff}")
    return out


if __name__ == "__main__":
    main()
