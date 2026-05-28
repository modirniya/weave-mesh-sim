"""Bandwidth-flood intensity sweep (Path A Phase 4)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from mesh.adversary import BandwidthFlooderNode
from mesh.transport import SimulatedTransport
from sim.harness import Lab
from sim.metrics import collect
from sim.scenarios.adversarial_common import grid_positions, replace_with_attacker

N = 50
RATE_HZ = [10, 100, 500, 1000]
JUNK_SIZES = [64, 256, 1024, 4096]
SEEDS = [7, 8, 9]


@dataclass
class Row:
    rate_hz: int
    junk_size: int
    seed: int
    delivered_honest: int
    of_honest: int
    delivery_rate: float
    latency_p99_ms: float


def run_one(rate_hz: int, junk_size: int, seed: int) -> Row:
    SimulatedTransport.reset_registry()
    positions = grid_positions(N, side=150.0, seed=seed)
    ctx = Lab.build(positions=positions, seed=seed,
                   world_w=150.0, world_h=150.0, range_m=30.0)
    ctx.prime_discovery(run_until_s=1.0)
    flooder = replace_with_attacker(ctx, N - 1, BandwidthFlooderNode,
                                    rate_hz=float(rate_hz), junk_size=junk_size)
    delivered = {nid: 0 for nid in ctx.nodes if nid != N - 1}
    for nid in delivered:
        ctx.nodes[nid].on_message(lambda f, n=nid: delivered.__setitem__(n, delivered[n] + 1))
    flooder.start(until_s=5.0)
    ctx.nodes[0].publish(b"honest")
    ctx.sched.run_until(6.0)
    got = sum(1 for v in delivered.values() if v > 0)
    m = collect(
        ctx.log, scenario="bw_sweep", seed=seed, nodes=N,
        sim_duration_s=6.0, expected_recipients_per_msg=N - 1,
    )
    return Row(
        rate_hz=rate_hz, junk_size=junk_size, seed=seed,
        delivered_honest=got, of_honest=N,
        delivery_rate=got / max(N - 1, 1),
        latency_p99_ms=m.latency_p99_ms,
    )


def main():
    rows = [run_one(r, j, s) for r in RATE_HZ for j in JUNK_SIZES for s in SEEDS]
    out_dir = Path("results/sweeps")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = {
        "scenario": "bandwidth_cliff",
        "rate_hz": RATE_HZ, "junk_sizes": JUNK_SIZES, "seeds": SEEDS,
        "rows": [asdict(r) for r in rows],
    }
    (out_dir / "bandwidth_cliff.json").write_text(json.dumps(out, indent=2))
    # find the (rate, size) combo where mean DR drops below 50%
    by_combo: dict[tuple, list[float]] = {}
    for r in rows:
        by_combo.setdefault((r.rate_hz, r.junk_size), []).append(r.delivery_rate)
    cliffs = []
    for (rate, size), drs in by_combo.items():
        mean_dr = sum(drs) / len(drs)
        if mean_dr < 0.50:
            cliffs.append((rate, size, mean_dr))
    print(f"bandwidth-flood combos with mean DR < 50%: {cliffs}")
    return out


if __name__ == "__main__":
    main()
