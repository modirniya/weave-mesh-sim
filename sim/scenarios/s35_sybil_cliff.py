"""Scenario 35 — sybil_cliff (Path A Phase 1).

Run the sybil-fraction sweep, fit the cliff, write the visualization.

PASS: cliff is identified at >= 20% (no regression vs v1.0 finding for s17).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from sim.metrics import MetricsReport, collect
from mesh.protocol import EventLog
from sim.sweeps.sybil_sweep import RATIOS, SEEDS, find_cliff, run_one

NAME = "35_sybil_cliff"
SEED = 35


@dataclass
class Result:
    metrics: MetricsReport
    cliff_ratio: float | None
    rows: list


def run(seed: int = SEED) -> Result:
    rows = []
    for ratio in RATIOS:
        for s in SEEDS:
            rows.append(run_one(ratio, s))
    cliff = find_cliff(rows)
    # Build a tiny metrics report so the run integrates with the runner.
    log = EventLog()
    metrics = collect(
        log, scenario=NAME, seed=seed, nodes=0, sim_duration_s=0.0,
        extra={"cliff_ratio_at_50pct": cliff, "n_runs": len(rows)},
    )
    return Result(metrics=metrics, cliff_ratio=cliff, rows=rows)


def pass_criteria(r: Result) -> bool:
    if r.cliff_ratio is None:
        # No cliff found within the sampled range — protocol survived all
        # tested ratios up to 60%. That's a strong positive result.
        return True
    return r.cliff_ratio >= 0.20


def _plot(rows, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    by_ratio: dict[float, list[float]] = {}
    for r in rows:
        by_ratio.setdefault(r.ratio, []).append(r.delivery_rate)
    ratios = sorted(by_ratio.keys())
    means = [sum(by_ratio[r]) / len(by_ratio[r]) for r in ratios]
    p_lo = [min(by_ratio[r]) for r in ratios]
    p_hi = [max(by_ratio[r]) for r in ratios]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(ratios, means, marker="o", label="mean")
    ax.fill_between(ratios, p_lo, p_hi, alpha=0.2, label="min/max across seeds")
    ax.axhline(0.50, color="red", linestyle="--", linewidth=0.8, label="50% threshold")
    ax.set_xlabel("sybil fraction")
    ax.set_ylabel("honest mean delivery rate")
    ax.set_ylim(0, 1.05)
    ax.set_title("Sybil cliff sweep")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.savefig(out_path, dpi=100, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    _plot(r.rows, Path("visualizations/samples/s35_sybil_cliff.png"))
    r.metrics.pretty()
    print(f"cliff at 50% threshold: {r.cliff_ratio}")
    print("PASS" if pass_criteria(r) else "FAIL")
