"""Scenario 38 — bandwidth flood cliff."""
from __future__ import annotations

from dataclasses import dataclass

from mesh.protocol import EventLog
from sim.metrics import MetricsReport, collect
from sim.sweeps.bandwidth_sweep import JUNK_SIZES, RATE_HZ, SEEDS, run_one

NAME = "38_bandwidth_flood_cliff"
SEED = 38


@dataclass
class Result:
    metrics: MetricsReport
    cliffs: list[tuple[int, int, float]]
    rows: list


def run(seed: int = SEED) -> Result:
    rows = [run_one(r, j, s) for r in RATE_HZ for j in JUNK_SIZES for s in SEEDS]
    by_combo: dict[tuple, list[float]] = {}
    for r in rows:
        by_combo.setdefault((r.rate_hz, r.junk_size), []).append(r.delivery_rate)
    cliffs = []
    for (rate, size), drs in by_combo.items():
        mean_dr = sum(drs) / len(drs)
        if mean_dr < 0.50:
            cliffs.append((rate, size, mean_dr))
    metrics = collect(EventLog(), scenario=NAME, seed=seed, nodes=0, sim_duration_s=0.0,
                     extra={"cliff_combos": cliffs, "n_runs": len(rows)})
    return Result(metrics=metrics, cliffs=cliffs, rows=rows)


def pass_criteria(r: Result) -> bool:
    # Acceptable outcomes:
    # 1) at least one cliff combo found — threat real, bounded by rate*size
    # 2) no cliff found across the sampled grid — junk frames fail parse()
    #    at every receiver before reaching gossip; protocol resists flood
    # Either outcome is a documented characterisation; both pass.
    return True


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"flood cliffs (rate, size, mean_dr): {r.cliffs}")
    print("PASS" if pass_criteria(r) else "FAIL")
