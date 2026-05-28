"""Epidemic / flooding unicast (spec §5.4).

Treat the unicast frame as a gossip-broadcast: every node that receives it
re-broadcasts to all neighbors (gossip-style suppression still applies via
the regular gossip path).
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from mesh.protocol.routing.base import UnicastRouter

if TYPE_CHECKING:
    from mesh.node import Node
    from mesh.protocol.message import Frame


class EpidemicRouter(UnicastRouter):
    def select_next_hops(self, node: Node, frame: Frame) -> list[int]:
        # broadcast to all current neighbors except the one we just heard from
        # (transport will dedup via the same gossip dedup machinery)
        return list(node.transport.neighbors())
