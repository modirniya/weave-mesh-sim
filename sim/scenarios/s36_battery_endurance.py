"""Scenario 36 — battery_endurance_3hr (Path A Phase 2).

Load model is documented in `docs/sweeps/battery_load_model.md`.

PASS:
  - median node consumes <= 25% of battery
  - p95 node consumes <= 60%
  - no node dies (battery > 0 at all times)
"""
from __future__ import annotations

import os
import random
import statistics
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from mesh.node import NodeConfig
from mesh.protocol import GossipConfig
from sim.battery import BatteryConfig
from sim.channel import ChannelConfig
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.mobility import ClusterFormationMobility
from sim.scenarios.adversarial_common import grid_positions

NAME = "36_battery_endurance_3hr"
SEED = 36
DEFAULT_N = 500
FULL_SCALE_N = 60_000

SIM_DURATION_S = 3 * 3600  # 3 hours simulated


@dataclass
class Result:
    metrics: MetricsReport
    median_consumed: float
    p95_consumed: float
    min_remaining: float
    n: int


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * pct
    f = int(k)
    c = min(f + 1, len(s) - 1)
    if f == c:
        return s[f]
    return s[f] + (s[c] - s[f]) * (k - f)


def run(seed: int = SEED, n: int | None = None) -> Result:
    n = n or (FULL_SCALE_N if os.getenv("MESH_FULL_SCALE") else DEFAULT_N)
    rng = random.Random(seed)
    side = 250.0
    positions = grid_positions(n, side=side, seed=seed)
    hotspots = [(50, 50), (200, 50), (50, 200), (200, 200)]
    ctx = Lab.build(
        positions=positions, seed=seed,
        world_w=side, world_h=side, range_m=30.0,
        channel=ChannelConfig(
            base_latency_ms=25.0, jitter_latency_ms=25.0, loss_prob=0.05,
            discovery_latency_ms=80.0, density_loss_scale=0.001,
            mac_contention_threshold=20, mac_collision_prob=0.05,
        ),
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=0.7, suppression_counter=3, initial_ttl=20),
            antiabuse=None,
            battery=BatteryConfig(),
        ),
        mobility=ClusterFormationMobility(hotspots=hotspots, speed_mps=0.3),
    )
    ctx.prime_discovery(run_until_s=2.0)
    for n_a, n_b in ((a, b) for a in ctx.nodes.values() for b in ctx.nodes.values() if a is not b):
        # prime session directory so unicasts route
        n_a.teach_session(n_b.identity.public_bytes, n_b.session.public_bytes)

    # Mobility ticks every 30s
    ctx.schedule_mobility(step_dt=30.0, until_s=SIM_DURATION_S)

    # Broadcast load: ~1 per 5 min per node (use Poisson via uniform jitter)
    broadcast_period_s = 300.0
    unicast_period_s = 600.0
    node_ids = list(ctx.nodes.keys())

    def schedule_publishes(nid: int, period: float, jitter_frac: float = 0.3):
        # initial delay random in [0, period)
        first_at = rng.uniform(0, period)
        def fire():
            if ctx.sched.now >= SIM_DURATION_S:
                return
            ctx.nodes[nid].publish(b"chatter")
            next_dt = period * (1 + rng.uniform(-jitter_frac, jitter_frac))
            ctx.sched.schedule(next_dt, fire)
        ctx.sched.schedule(first_at, fire)

    def schedule_unicasts(nid: int, period: float, jitter_frac: float = 0.3):
        first_at = rng.uniform(0, period)
        def fire():
            if ctx.sched.now >= SIM_DURATION_S:
                return
            target = rng.choice([x for x in node_ids if x != nid])
            try:
                ctx.nodes[nid].send_unicast(
                    ctx.nodes[target].identity.public_bytes,
                    ctx.nodes[target].session.public_bytes,
                    b"dm",
                )
            except Exception:
                pass
            next_dt = period * (1 + rng.uniform(-jitter_frac, jitter_frac))
            ctx.sched.schedule(next_dt, fire)
        ctx.sched.schedule(first_at, fire)

    for nid in node_ids:
        schedule_publishes(nid, broadcast_period_s)
        schedule_unicasts(nid, unicast_period_s)

    # Idle accounting tick — every 60s call .idle(60) on every battery
    def idle_tick():
        if ctx.sched.now >= SIM_DURATION_S:
            return
        for node in ctx.nodes.values():
            if node.battery is not None:
                node.battery.idle(60.0)
        ctx.sched.schedule(60.0, idle_tick)
    ctx.sched.schedule(60.0, idle_tick)

    ctx.sched.run_until(SIM_DURATION_S)

    consumed = []
    min_remaining = 1.0
    for node in ctx.nodes.values():
        if node.battery is None:
            continue
        c = 1.0 - node.battery.level
        consumed.append(c)
        if node.battery.level < min_remaining:
            min_remaining = node.battery.level
    median_c = statistics.median(consumed)
    p95_c = _percentile(consumed, 0.95)

    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=n,
        sim_duration_s=SIM_DURATION_S,
        extra={
            "median_consumed_pct": median_c * 100,
            "p95_consumed_pct": p95_c * 100,
            "min_battery_remaining_pct": min_remaining * 100,
            "n": n,
        },
    )
    return Result(metrics=metrics, median_consumed=median_c, p95_consumed=p95_c,
                  min_remaining=min_remaining, n=n)


def pass_criteria(r: Result) -> bool:
    return (
        r.median_consumed <= 0.25
        and r.p95_consumed <= 0.60
        and r.min_remaining > 0.0
    )


def _plot(r: Result, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # We don't have per-node histograms exported (would require recording per-tick)
    # so this plot is just the headline numbers — useful for the docs page.
    fig, ax = plt.subplots(figsize=(7, 4))
    bars = ax.bar(
        ["median consumed", "p95 consumed", "min remaining"],
        [r.median_consumed * 100, r.p95_consumed * 100, r.min_remaining * 100],
        color=["steelblue", "indianred", "seagreen"],
    )
    ax.axhline(25, linestyle="--", color="red", linewidth=0.5, label="median target")
    ax.axhline(60, linestyle=":", color="darkred", linewidth=0.5, label="p95 target")
    ax.set_ylabel("%")
    ax.set_title(f"Battery endurance 3hr — N={r.n}")
    ax.legend()
    for b in bars:
        h = b.get_height()
        ax.annotate(f"{h:.1f}%", (b.get_x() + b.get_width() / 2, h),
                    ha="center", va="bottom")
    fig.savefig(out_path, dpi=100, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    _plot(r, Path(f"visualizations/samples/{NAME}.png"))
    r.metrics.pretty()
    print(
        f"median consumed: {r.median_consumed*100:.1f}%  "
        f"p95: {r.p95_consumed*100:.1f}%  "
        f"min remaining: {r.min_remaining*100:.1f}%"
    )
    print("PASS" if pass_criteria(r) else "FAIL")
