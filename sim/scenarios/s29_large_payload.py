"""Scenario 29 — large_payload.

Broadcast a 1MB photo through the mesh. Measures bandwidth + data-path
behavior of large payloads.

WARNING — possibly optimistic vs hardware: see
docs/hardware_validation.md HW-3. The simulator delivers a 1MB payload
in one transport call modulo loss+latency; real Wi-Fi Aware
fragmentation, per-peer data-path setup, and airtime competition mean
hardware will be substantially slower.

Set `MESH_REALISM=conservative` for a more pessimistic configuration:
  - 4x discovery latency
  - 5x loss for payloads > 256 bytes
  - 250ms per-receiver data-path setup added to base latency

PASS: payload integrity preserved end-to-end; the 1MB broadcast reaches
>=50% of nodes in a small cluster within 30s (default) or 60s
(conservative mode).
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass

from mesh.node import NodeConfig
from mesh.protocol import GossipConfig
from sim.channel import ChannelConfig
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.scenarios.adversarial_common import grid_positions

NAME = "29_large_payload"
SEED = 29
N = 20
PAYLOAD_SIZE = 1024 * 1024  # 1MB
CONSERVATIVE = os.getenv("MESH_REALISM") == "conservative"


@dataclass
class Result:
    metrics: MetricsReport
    delivered: int
    integrity_ok: bool


def run(seed: int = SEED) -> Result:
    positions = grid_positions(N, side=100.0, seed=seed)
    if CONSERVATIVE:
        channel = ChannelConfig(
            loss_prob=0.10,                         # 5x baseline
            discovery_latency_ms=200.0,             # 4x
            base_latency_ms=450.0,                  # base + per-receiver setup
            jitter_latency_ms=300.0,
            density_loss_scale=0.0,
            mac_contention_threshold=20, mac_collision_prob=0.10,
        )
        sim_duration = 60.0
    else:
        channel = ChannelConfig(
            loss_prob=0.02, discovery_latency_ms=50.0,
            base_latency_ms=200.0, jitter_latency_ms=300.0,
            density_loss_scale=0.0,
            mac_contention_threshold=20, mac_collision_prob=0.05,
        )
        sim_duration = 30.0
    ctx = Lab.build(
        positions=positions, seed=seed, world_w=100, world_h=100, range_m=25.0,
        channel=channel,
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=1.0, suppression_counter=5, initial_ttl=15),
            antiabuse=None,
        ),
    )
    ctx.prime_discovery(run_until_s=2.0)
    payload = b"\x42" * PAYLOAD_SIZE
    expected_hash = hashlib.sha256(payload).digest()
    integrity = [True]
    received = {i: 0 for i in ctx.nodes}

    def check(f, n):
        received[n] += 1
        if hashlib.sha256(f.payload).digest() != expected_hash:
            integrity[0] = False
    for nid in ctx.nodes:
        ctx.nodes[nid].on_message(lambda f, n=nid: check(f, n))
    ctx.nodes[0].publish(payload)
    ctx.sched.run_until(sim_duration)
    got = sum(1 for v in received.values() if v > 0)
    metrics = collect(ctx.log, scenario=NAME, seed=seed, nodes=N, sim_duration_s=sim_duration,
                     expected_recipients_per_msg=N - 1, bytes_per_frame=PAYLOAD_SIZE + 200,
                     extra={"integrity_ok": integrity[0], "delivered": got,
                            "conservative_mode": CONSERVATIVE})
    return Result(metrics=metrics, delivered=got, integrity_ok=integrity[0])


def pass_criteria(r: Result) -> bool:
    return r.integrity_ok and r.delivered / (N - 1) >= 0.50


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"delivered: {r.delivered}/{N - 1}; integrity: {r.integrity_ok}")
    print("PASS" if pass_criteria(r) else "FAIL")
