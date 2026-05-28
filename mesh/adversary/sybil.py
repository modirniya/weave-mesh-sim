"""Sybil attacker: one operator running N fake identities.

A SybilAttacker is a *helper* that produces multiple Node instances each
with distinct identities, all controlled by the attacker. They behave
honestly (signed messages, no spamming) — the threat is volume of
controlled identities.
"""
from __future__ import annotations

import random
from typing import TYPE_CHECKING

from mesh.crypto import Identity
from mesh.node import Node, NodeConfig
from mesh.protocol import EventLog
from mesh.transport import SimulatedTransport

if TYPE_CHECKING:
    from sim.channel import Channel
    from sim.scheduler import Scheduler
    from sim.world import Position, World


class SybilAttacker:
    """Spawn N identities controlled by one operator."""

    def __init__(self, operator_seed: bytes = b"\x00") -> None:
        self._operator_seed = operator_seed
        self.identities: list[Identity] = []
        self.nodes: list[Node] = []

    def spawn(
        self,
        n: int,
        starting_id: int,
        world: "World",
        position_of: callable,
        channel: "Channel",
        sched: "Scheduler",
        log: EventLog,
        node_config: NodeConfig | None = None,
    ) -> list[Node]:
        for i in range(n):
            nid = starting_id + i
            world.add_node(nid, position_of(i))
            t = SimulatedTransport(nid, world, channel, sched)
            seed_bytes = (int.from_bytes(self._operator_seed.ljust(8, b"\x00")[:8], "big") + i).to_bytes(32, "big")
            ident = Identity.generate(seed=seed_bytes)
            node = Node(nid, ident, t, config=node_config or NodeConfig(antiabuse=None),
                        rng=random.Random(nid), event_log=log,
                        time_source=lambda s=sched: s.now)
            self.identities.append(ident)
            self.nodes.append(node)
        return self.nodes
