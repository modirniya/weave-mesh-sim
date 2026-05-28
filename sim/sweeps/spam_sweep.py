"""Spammer rate cliff sweep (Path A Phase 4)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from mesh.adversary import SpammerNode
from mesh.node import NodeConfig
from mesh.protocol import GossipConfig
from mesh.protocol.antiabuse import AntiAbuseConfig, RateLimitConfig
from mesh.transport import SimulatedTransport
from sim.harness import Lab
from sim.metrics import collect
from sim.scenarios.adversarial_common import grid_positions, replace_with_attacker

N_HONEST = 60
N_SPAMMERS = 3
RATES_HZ = [1, 5, 10, 25, 50, 100, 250, 500, 1000]
SEEDS = [11, 22, 33]


@dataclass
class Row:
    rate_hz: int
    seed: int
    delivered_honest: int
    of_honest: int
    delivery_rate: float
    spam_dropped: int


def run_one(rate_hz: int, seed: int) -> Row:
    SimulatedTransport.reset_registry()
    positions = grid_positions(N_HONEST + N_SPAMMERS, side=150.0, seed=seed)
    ctx = Lab.build(
        positions=positions, seed=seed,
        world_w=150.0, world_h=150.0, range_m=30.0,
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=0.75, suppression_counter=3, initial_ttl=20),
            antiabuse=AntiAbuseConfig(
                rate_limit=RateLimitConfig(max_msgs_per_minute=30, window_s=60),
                pow=None, reputation=None,
            ),
        ),
    )
    ctx.prime_discovery(run_until_s=1.5)
    spammer_ids = list(positions.keys())[-N_SPAMMERS:]
    spammers = [
        replace_with_attacker(ctx, sid, SpammerNode, rate_hz=float(rate_hz), payload=b"S")
        for sid in spammer_ids
    ]
    for sp in spammers:
        sp.start(until_s=10.0)
    delivered = {nid: 0 for nid in ctx.nodes if nid not in spammer_ids}
    for nid in delivered:
        ctx.nodes[nid].on_message(lambda f, n=nid: delivered.__setitem__(n, delivered[n] + 1))
    ctx.nodes[0].publish(b"honest")
    ctx.sched.run_until(12.0)
    got = sum(1 for v in delivered.values() if v > 0)
    drops = sum(1 for e in ctx.log if e.kind == "drop_rate_limited")
    _ = collect(
        ctx.log, scenario="spam_sweep", seed=seed, nodes=N_HONEST + N_SPAMMERS,
        sim_duration_s=12.0, expected_recipients_per_msg=N_HONEST - 1,
    )
    return Row(
        rate_hz=rate_hz, seed=seed,
        delivered_honest=got, of_honest=N_HONEST,
        delivery_rate=got / max(N_HONEST - 1, 1),
        spam_dropped=drops,
    )


def find_cliff(rows: list[Row], threshold: float = 0.50) -> int | None:
    by_rate: dict[int, list[float]] = {}
    for r in rows:
        by_rate.setdefault(r.rate_hz, []).append(r.delivery_rate)
    means = sorted((rate, sum(v) / len(v)) for rate, v in by_rate.items())
    for rate, m in means:
        if m < threshold:
            return rate
    return None


def main():
    rows = [run_one(r, s) for r in RATES_HZ for s in SEEDS]
    cliff = find_cliff(rows)
    out_dir = Path("results/sweeps")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = {
        "scenario": "spam_cliff",
        "rates_hz": RATES_HZ, "seeds": SEEDS,
        "rows": [asdict(r) for r in rows],
        "cliff_rate_at_50pct_threshold": cliff,
    }
    (out_dir / "spam_cliff.json").write_text(json.dumps(out, indent=2))
    print(f"spam cliff (50% threshold): {cliff} Hz")
    return out


if __name__ == "__main__":
    main()
