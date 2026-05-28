"""Spammer: publishes valid signed broadcasts at extreme rate."""
from __future__ import annotations

from mesh.node import Node


class SpammerNode(Node):
    def __init__(self, *args, rate_hz: float = 100.0, payload: bytes = b"SPAM", **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._rate_hz = rate_hz
        self._payload = payload
        self._running = False

    def start(self, until_s: float) -> None:
        """Schedule periodic publishes until `until_s` simulated."""
        self._running = True
        interval = 1.0 / self._rate_hz

        def tick():
            if not self._running or self._now() >= until_s:
                return
            self.publish(self._payload)
            self._emit("spam_publish", b"")
            # schedule next via parent's scheduler if available — fall back to
            # absolute time using the scheduler reachable through the transport
            # (every SimulatedTransport carries one)
            sched = getattr(self.transport, "_scheduler", None)
            if sched is not None:
                sched.schedule(interval, tick)

        sched = getattr(self.transport, "_scheduler", None)
        if sched is not None:
            sched.schedule(0.0, tick)
