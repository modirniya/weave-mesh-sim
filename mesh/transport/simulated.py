"""In-memory simulated Wi-Fi-Aware-like transport (spec §4).

A SimulatedTransport is bound to (World, Channel, Scheduler) and one node id.
It discovers neighbors via the world, applies channel loss + latency on
delivery, and invokes the registered frame handler on the receiver's
transport at the scheduled delivery time.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from mesh.transport.base import FrameHandler, Transport

if TYPE_CHECKING:
    from sim.channel import Channel
    from sim.scheduler import Scheduler
    from sim.world import World


class SimulatedTransport(Transport):
    # Class-level registry so a sender can locate other transports by node id
    _registry: dict[int, "SimulatedTransport"] = {}

    def __init__(
        self,
        node_id: int,
        world: World,
        channel: Channel,
        scheduler: Scheduler,
    ) -> None:
        self._node_id = node_id
        self._world = world
        self._channel = channel
        self._scheduler = scheduler
        self._handler: FrameHandler | None = None
        # neighbors that have been "discovered" (after discovery latency)
        self._discovered: set[int] = set()
        # frames sent / received counters for metrics
        self.frames_sent = 0
        self.frames_received = 0
        SimulatedTransport._registry[node_id] = self

    @classmethod
    def reset_registry(cls) -> None:
        cls._registry.clear()

    # --- Transport interface ---------------------------------------------

    @property
    def local_id(self) -> int:
        return self._node_id

    def neighbors(self) -> set[int]:
        # Filter live in-range neighbors against the discovered set.
        in_range = self._world.neighbors_of(self._node_id)
        # New neighbors take a discovery delay before showing up.
        newly_seen = in_range - self._discovered
        for nid in newly_seen:
            delay = self._channel.discovery_delay_s()
            self._scheduler.schedule(delay, lambda i=nid: self._discovered.add(i))
        # Drop neighbors that left range immediately.
        self._discovered &= in_range
        return set(self._discovered)

    def broadcast(self, frame: bytes) -> None:
        # neighbors() also drives discovery as a side effect; call it once.
        neigh = self.neighbors()
        self.frames_sent += 1
        self._channel.note_send()
        self._channel.begin_tx(self._node_id)
        in_area = self._channel.concurrent_tx_in_area(self._node_id, neigh)
        density = len(neigh)
        for nid in neigh:
            self._deliver(nid, frame, density, in_area)
        # release the tx slot after the longest possible latency
        # End the tx slot after a realistic frame duration (~10ms airtime +
        # propagation jitter). Keeping this short prevents serial relays at
        # the same node from artificially counting as concurrent transmissions.
        self._scheduler.schedule(0.02, lambda: self._channel.end_tx(self._node_id))

    def send(self, neighbor_id: int, frame: bytes) -> None:
        neigh = self.neighbors()
        if neighbor_id not in neigh:
            return  # silently dropped: out of range
        self.frames_sent += 1
        self._channel.note_send()
        self._channel.begin_tx(self._node_id)
        in_area = self._channel.concurrent_tx_in_area(self._node_id, neigh)
        self._deliver(neighbor_id, frame, len(neigh), in_area)
        # End the tx slot after a realistic frame duration (~10ms airtime +
        # propagation jitter). Keeping this short prevents serial relays at
        # the same node from artificially counting as concurrent transmissions.
        self._scheduler.schedule(0.02, lambda: self._channel.end_tx(self._node_id))

    def on_frame(self, handler: FrameHandler) -> None:
        self._handler = handler

    # --- internals --------------------------------------------------------

    def _deliver(self, dest_id: int, frame: bytes, density: int, in_area: int) -> None:
        # Channel applies loss now (decision deterministic at send time).
        if self._channel.should_drop(density, in_area):
            return
        delay = self._channel.sample_latency_s()
        self._scheduler.schedule(delay, lambda: self._receive(dest_id, frame))

    def _receive(self, dest_id: int, frame: bytes) -> None:
        dst = self._registry.get(dest_id)
        if dst is None:
            return
        # Re-check that we're still in range at delivery time; if not, drop.
        if self._node_id not in self._world.neighbors_of(dest_id):
            return
        dst.frames_received += 1
        if dst._handler is not None:
            dst._handler(frame, dst)
