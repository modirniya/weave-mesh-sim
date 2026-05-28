"""Eclipse attacker: refuses to relay messages from specific victim identities."""
from __future__ import annotations

from mesh.node import Node
from mesh.protocol.message import Frame


class EclipseAttackerNode(Node):
    def __init__(self, *args, victims: set[bytes] | None = None, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._victims: set[bytes] = victims or set()

    def add_victim(self, identity_pk: bytes) -> None:
        self._victims.add(identity_pk)

    def _maybe_relay(self, f: Frame) -> None:
        if f.sender_pk in self._victims:
            self._emit("eclipse_drop", f.msg_id)
            return
        super()._maybe_relay(f)
