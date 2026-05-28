"""Probabilistic gossip with counter-based suppression (spec §5.3).

Tunable parameters live in GossipConfig — never hardcoded (ADR 003).
"""
from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass
class GossipConfig:
    rebroadcast_probability: float = 0.7  # p
    suppression_counter: int = 3  # k — don't rebroadcast after hearing k copies
    initial_ttl: int = 16  # hops


class GossipPolicy:
    """Stateless decision policy: given (heard_count, ttl_left), should we relay?"""

    def __init__(self, config: GossipConfig, rng: random.Random) -> None:
        self.config = config
        self._rng = rng

    def should_rebroadcast(self, heard_count: int, ttl_left: int) -> bool:
        if ttl_left <= 0:
            return False
        if heard_count > self.config.suppression_counter:
            return False
        return self._rng.random() < self.config.rebroadcast_probability
