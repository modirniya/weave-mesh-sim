"""Black hole: accepts messages but never forwards them."""
from __future__ import annotations

from mesh.node import Node
from mesh.protocol.message import Frame


class BlackHoleNode(Node):
    def _maybe_relay(self, f: Frame) -> None:
        # Refuse to relay anything. Log the refusal so it's measurable.
        self._emit("blackhole_drop", f.msg_id)
        return
