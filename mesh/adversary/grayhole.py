"""Gray hole: selectively drops a fraction of relays."""
from __future__ import annotations

from mesh.node import Node
from mesh.protocol.message import Frame


class GrayHoleNode(Node):
    def __init__(self, *args, drop_rate: float = 0.5, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._drop_rate = drop_rate

    def _maybe_relay(self, f: Frame) -> None:
        if self._rng.random() < self._drop_rate:
            self._emit("grayhole_drop", f.msg_id)
            return
        super()._maybe_relay(f)
