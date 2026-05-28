"""Channel model: latency, loss, MAC contention (spec §6.2).

Phase 2 implements latency + loss. MAC contention modeling is layered on
in Phase 3 by tracking concurrent in-flight transmissions per neighborhood.
"""
from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass
class ChannelConfig:
    """All knobs in one place so scenarios can override deterministically."""

    base_latency_ms: float = 50.0
    jitter_latency_ms: float = 50.0  # uniform jitter on top of base latency
    loss_prob: float = 0.05  # baseline per-frame loss probability
    density_loss_scale: float = 0.005  # added loss per extra neighbor in range
    discovery_latency_ms: float = 200.0  # delay before two new neighbors see each other
    mac_contention_threshold: int = 6  # >= this many simultaneous tx in a neighborhood => collisions likely
    mac_collision_prob: float = 0.30  # extra loss per excess concurrent tx


class Channel:
    """Stochastic medium between transports."""

    def __init__(self, config: ChannelConfig, rng: random.Random) -> None:
        self.config = config
        self._rng = rng
        # per-neighborhood concurrent transmission counters, updated by transport
        self._concurrent_tx: dict[int, int] = {}
        # metrics
        self.frames_sent = 0
        self.frames_dropped_loss = 0
        self.frames_dropped_collision = 0

    # --- latency ----------------------------------------------------------

    def sample_latency_s(self) -> float:
        c = self.config
        return (c.base_latency_ms + self._rng.uniform(0, c.jitter_latency_ms)) / 1000.0

    def discovery_delay_s(self) -> float:
        return self.config.discovery_latency_ms / 1000.0

    # --- loss / collision -------------------------------------------------

    def should_drop(self, neighbor_density: int, concurrent_tx: int) -> bool:
        c = self.config
        p = c.loss_prob + max(0, neighbor_density - 1) * c.density_loss_scale
        excess = max(0, concurrent_tx - c.mac_contention_threshold + 1)
        p += excess * c.mac_collision_prob
        p = min(p, 0.99)
        drop = self._rng.random() < p
        if drop:
            if excess > 0 and self._rng.random() < (excess * c.mac_collision_prob) / p:
                self.frames_dropped_collision += 1
            else:
                self.frames_dropped_loss += 1
        return drop

    def note_send(self) -> None:
        self.frames_sent += 1

    # --- MAC contention bookkeeping --------------------------------------

    def begin_tx(self, sender_id: int) -> None:
        self._concurrent_tx[sender_id] = self._concurrent_tx.get(sender_id, 0) + 1

    def end_tx(self, sender_id: int) -> None:
        n = self._concurrent_tx.get(sender_id, 0)
        if n <= 1:
            self._concurrent_tx.pop(sender_id, None)
        else:
            self._concurrent_tx[sender_id] = n - 1

    def concurrent_tx_in_area(self, sender_id: int, neighbors: set[int]) -> int:
        # sum of in-flight tx among sender + any neighbor
        return self._concurrent_tx.get(sender_id, 0) + sum(
            self._concurrent_tx.get(n, 0) for n in neighbors
        )
