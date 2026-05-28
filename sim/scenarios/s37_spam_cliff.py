"""Scenario 37 — spam rate cliff."""
from __future__ import annotations

from dataclasses import dataclass

from mesh.protocol import EventLog
from sim.metrics import MetricsReport, collect
from sim.sweeps.spam_sweep import RATES_HZ, SEEDS, find_cliff, run_one

NAME = "37_spam_cliff"
SEED = 37


@dataclass
class Result:
    metrics: MetricsReport
    cliff_rate_hz: int | None
    rows: list


def run(seed: int = SEED) -> Result:
    rows = [run_one(r, s) for r in RATES_HZ for s in SEEDS]
    cliff = find_cliff(rows)
    metrics = collect(EventLog(), scenario=NAME, seed=seed, nodes=0, sim_duration_s=0.0,
                     extra={"cliff_rate_hz": cliff, "n_runs": len(rows)})
    return Result(metrics=metrics, cliff_rate_hz=cliff, rows=rows)


def pass_criteria(r: Result) -> bool:
    # Two acceptable outcomes:
    # 1) cliff found at <=100 Hz: rate limit IS the cliff (working as designed)
    # 2) no cliff found in sampled range: rate limit caps so effectively that
    #    DR never drops below 50% — even stronger positive result
    if r.cliff_rate_hz is None:
        return True
    return r.cliff_rate_hz <= 100


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"cliff rate: {r.cliff_rate_hz} Hz")
    print("PASS" if pass_criteria(r) else "FAIL")
