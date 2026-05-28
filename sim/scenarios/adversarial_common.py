"""Shared helpers for Group D adversarial scenarios."""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Type

from mesh.crypto import Identity
from mesh.node import Node, NodeConfig
from mesh.protocol import GossipConfig
from mesh.transport import SimulatedTransport
from sim.channel import ChannelConfig
from sim.harness import Lab, LabContext
from sim.world import Position


def grid_positions(n: int, side: float = 200.0, jitter: float = 5.0, seed: int = 0) -> dict[int, Position]:
    rng = random.Random(seed)
    cols = int(n ** 0.5) + 1
    positions = {}
    for i in range(n):
        r, c = divmod(i, cols)
        x = (c + 0.5) * side / cols + rng.uniform(-jitter, jitter)
        y = (r + 0.5) * side / cols + rng.uniform(-jitter, jitter)
        positions[i] = Position(min(max(x, 0), side), min(max(y, 0), side))
    return positions


def build_adversarial_lab(
    *,
    n_honest: int,
    seed: int,
    side: float = 200.0,
    range_m: float = 30.0,
    extra_attacker_ids: list[int] | None = None,
) -> LabContext:
    """Build a Lab with N honest nodes; reserve IDs for attackers."""
    positions = grid_positions(n_honest, side=side, seed=seed)
    if extra_attacker_ids:
        rng = random.Random(seed + 1)
        for aid in extra_attacker_ids:
            positions[aid] = Position(rng.uniform(0, side), rng.uniform(0, side))
    return Lab.build(
        positions=positions,
        seed=seed,
        world_w=side, world_h=side, range_m=range_m,
        channel=ChannelConfig(
            base_latency_ms=20.0, jitter_latency_ms=20.0,
            loss_prob=0.03, discovery_latency_ms=30.0,
            density_loss_scale=0.001,
            mac_contention_threshold=30, mac_collision_prob=0.05,
        ),
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=0.75, suppression_counter=3, initial_ttl=20),
            antiabuse=None,
        ),
    )


def replace_with_attacker(ctx: LabContext, nid: int, klass: Type[Node], **kwargs) -> Node:
    """Replace an existing honest node with an attacker subclass."""
    old = ctx.nodes[nid]
    # transport stays; rebuild node bound to same transport
    new = klass(
        nid,
        old.identity,
        old.transport,
        config=old.config,
        rng=random.Random(nid * 17 + 1),
        event_log=ctx.log,
        time_source=lambda s=ctx.sched: s.now,
        **kwargs,
    )
    ctx.nodes[nid] = new
    # Re-register the new handler on the transport (old still bound by closure
    # via transport.on_frame — but Transport.on_frame replaces).
    old.transport.on_frame(new._on_frame)
    return new


def add_new_attacker(ctx: LabContext, nid: int, klass: Type[Node], pos: Position, **kwargs) -> Node:
    """Add a brand-new attacker node at position."""
    ctx.world.add_node(nid, pos)
    t = SimulatedTransport(nid, ctx.world, ctx.channel, ctx.sched)
    ctx.transports[nid] = t
    ident = Identity.generate(seed=(nid * 12345).to_bytes(32, "big"))
    node = klass(
        nid, ident, t,
        config=NodeConfig(antiabuse=None,
                          gossip=GossipConfig(rebroadcast_probability=1.0,
                                              suppression_counter=10, initial_ttl=20)),
        rng=random.Random(nid),
        event_log=ctx.log,
        time_source=lambda s=ctx.sched: s.now,
        **kwargs,
    )
    ctx.nodes[nid] = node
    return node


@dataclass
class AdversarialResult:
    delivered: int
    of: int
    extra: dict
