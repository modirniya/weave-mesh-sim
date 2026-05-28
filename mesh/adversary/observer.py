"""Honest-but-curious observer: logs everything it sees passively.

Does NOT relay (so observation is non-disruptive) and records every
frame's metadata for off-line analysis (privacy / traffic-analysis tests).
"""
from __future__ import annotations

from mesh.node import Node
from mesh.protocol.message import Frame
from mesh.transport.base import Transport


class HonestButCuriousNode(Node):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.observed: list[dict] = []

    def _on_frame(self, raw: bytes, t: Transport) -> None:
        # capture observation metadata BEFORE dispatching
        try:
            from mesh.protocol.message import parse
            f = parse(raw)
            self.observed.append({
                "t": self._now(),
                "from_neighbor": t.local_id,
                "sender_pk": f.sender_pk.hex()[:16],
                "msg_id": f.msg_id.hex()[:16],
                "kind": f.kind,
                "hop": f.hop_count,
                "size": len(raw),
            })
        except ValueError:
            pass
        # do not relay — set both flags before super so _maybe_relay does nothing
        super()._on_frame(raw, t)

    def _maybe_relay(self, f: Frame) -> None:
        # passive observer never relays
        return
