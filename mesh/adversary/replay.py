"""Replay attacker: captures old broadcasts and re-injects them later."""
from __future__ import annotations

from mesh.node import Node
from mesh.protocol.message import Frame, parse
from mesh.transport.base import Transport


class ReplayAttackerNode(Node):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._captured: list[bytes] = []
        self._replay_count = 0

    def _on_frame(self, raw: bytes, t: Transport) -> None:
        # capture every well-formed frame
        try:
            _ = parse(raw)
            self._captured.append(raw)
            self._emit("replay_capture", None)
        except ValueError:
            pass
        super()._on_frame(raw, t)

    def replay_all(self) -> int:
        """Re-broadcast every captured frame as-is."""
        for raw in self._captured:
            self.transport.broadcast(raw)
            self._replay_count += 1
        self._emit("replay_burst", None, count=self._replay_count)
        return self._replay_count
