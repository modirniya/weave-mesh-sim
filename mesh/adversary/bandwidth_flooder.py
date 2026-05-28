"""Bandwidth flooder: blasts junk bytes to saturate the MAC layer."""
from __future__ import annotations

import os

from mesh.node import Node


class BandwidthFlooderNode(Node):
    def __init__(self, *args, rate_hz: float = 1000.0, junk_size: int = 1024, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._rate_hz = rate_hz
        self._junk_size = junk_size

    def start(self, until_s: float) -> None:
        interval = 1.0 / self._rate_hz

        def tick():
            if self._now() >= until_s:
                return
            # Broadcast raw junk; it'll be dropped at parse but it occupies the medium.
            self.transport.broadcast(os.urandom(self._junk_size))
            self._emit("bandwidth_flood", None)
            sched = getattr(self.transport, "_scheduler", None)
            if sched is not None:
                sched.schedule(interval, tick)

        sched = getattr(self.transport, "_scheduler", None)
        if sched is not None:
            sched.schedule(0.0, tick)
