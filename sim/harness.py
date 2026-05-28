"""Scenario harness: build world + channel + nodes + scheduler in one place.

Every scenario calls `Lab.build(...)` and gets back a context with the
scheduler, the world, the channel, every Node, and an EventLog. The
scenario writes its publish/receive logic against that context.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Callable

from mesh.crypto import Identity
from mesh.node import Node, NodeConfig
from mesh.protocol import EventLog
from mesh.transport import SimulatedTransport
from sim.channel import Channel, ChannelConfig
from sim.mobility import Mobility, StaticMobility
from sim.scheduler import Scheduler
from sim.world import Obstacle, Position, World


@dataclass
class LabContext:
    sched: Scheduler
    world: World
    channel: Channel
    nodes: dict[int, Node]
    transports: dict[int, SimulatedTransport]
    log: EventLog
    rng: random.Random
    mobility: Mobility = field(default_factory=StaticMobility)

    def prime_discovery(self, run_until_s: float = 0.5) -> None:
        for t in self.transports.values():
            t.neighbors()
        self.sched.run_until(run_until_s)

    def schedule_mobility(self, step_dt: float, until_s: float) -> None:
        """Periodically tick mobility until `until_s`."""
        t = step_dt
        def step():
            nonlocal t
            self.mobility.step(self.world, step_dt, self.rng)
            if t + step_dt <= until_s:
                t += step_dt
                self.sched.schedule(step_dt, step)
        self.sched.schedule(step_dt, step)


class Lab:
    @staticmethod
    def build(
        *,
        positions: dict[int, Position],
        seed: int = 0,
        world_w: float = 200.0,
        world_h: float = 200.0,
        range_m: float = 50.0,
        obstacles: list[Obstacle] | None = None,
        channel: ChannelConfig | None = None,
        node_config: Callable[[int], NodeConfig] | None = None,
        mobility: Mobility | None = None,
    ) -> LabContext:
        SimulatedTransport.reset_registry()
        sched = Scheduler()
        rng = random.Random(seed)
        ch = Channel(channel or ChannelConfig(), rng)
        world = World(world_w, world_h, range_m=range_m, obstacles=obstacles)
        for nid, pos in positions.items():
            world.add_node(nid, pos)
        log = EventLog()
        nodes: dict[int, Node] = {}
        transports: dict[int, SimulatedTransport] = {}
        for nid in positions:
            t = SimulatedTransport(nid, world, ch, sched)
            transports[nid] = t
            cfg = node_config(nid) if node_config else NodeConfig()
            seed_bytes = (seed * 1000003 + nid).to_bytes(32, "big", signed=False)
            n = Node(
                nid,
                Identity.generate(seed=seed_bytes),
                t,
                config=cfg,
                rng=random.Random(seed + nid),
                event_log=log,
                time_source=lambda s=sched: s.now,
            )
            nodes[nid] = n
        return LabContext(
            sched=sched,
            world=world,
            channel=ch,
            nodes=nodes,
            transports=transports,
            log=log,
            rng=rng,
            mobility=mobility or StaticMobility(),
        )
