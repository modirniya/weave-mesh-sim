"""Battery proxy (spec §6.1).

Each node has a `Battery` tracking energy units (0..1.0). Operations cost:
  - discovery cycle: small fixed cost
  - send/relay a frame: cost proportional to payload size
  - verify signature: cost per verify
  - sleep/idle: tiny decay
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class BatteryConfig:
    initial: float = 1.0
    cost_discovery: float = 0.00005
    cost_send_per_kb: float = 0.0002
    cost_verify: float = 0.00001
    cost_idle_per_s: float = 0.000001


class Battery:
    def __init__(self, config: BatteryConfig | None = None) -> None:
        self.config = config or BatteryConfig()
        self.level: float = self.config.initial
        self._spent = {"discovery": 0.0, "send": 0.0, "verify": 0.0, "idle": 0.0}

    def spend(self, category: str, amount: float) -> None:
        amount = max(0.0, amount)
        self.level = max(0.0, self.level - amount)
        self._spent[category] = self._spent.get(category, 0.0) + amount

    def discovery_tick(self) -> None:
        self.spend("discovery", self.config.cost_discovery)

    def send_frame(self, size_bytes: int) -> None:
        self.spend("send", self.config.cost_send_per_kb * (size_bytes / 1024.0))

    def verify(self) -> None:
        self.spend("verify", self.config.cost_verify)

    def idle(self, seconds: float) -> None:
        self.spend("idle", self.config.cost_idle_per_s * max(0.0, seconds))

    @property
    def is_dead(self) -> bool:
        return self.level <= 0.0

    @property
    def percent(self) -> float:
        return self.level * 100.0

    def breakdown(self) -> dict[str, float]:
        return dict(self._spent)
