"""Gradient routing (spec §5.4).

Each node tracks an estimated 'distance' (in hops) to known recipient
public keys based on observed contact frames. When forwarding a unicast
addressed to pk_dest, the node prefers next-hop neighbors that have a
smaller estimated distance to pk_dest.

This is a simplified bloom-of-counters approach: each node keeps
distance_estimate[recipient_pk][neighbor_id] = min hops we've seen the
recipient at, observed via that neighbor.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from mesh.protocol.routing.base import UnicastRouter

if TYPE_CHECKING:
    from mesh.node import Node
    from mesh.protocol.message import Frame


class GradientRouter(UnicastRouter):
    def __init__(self, fallback_to_flood: bool = True) -> None:
        self.fallback_to_flood = fallback_to_flood
        # recipient_pk -> {neighbor_id -> min_hops}
        self._distances: dict[bytes, dict[int, int]] = {}

    def observe_contact(self, node: Node, peer_pk: bytes, neighbor_id: int) -> None:
        # Heard a frame from peer_pk via neighbor_id (hop count attached).
        # The caller passes the frame's hop_count + 1 as the new estimate.
        pass  # the actual update happens in observe_with_hops below

    def observe_with_hops(self, peer_pk: bytes, neighbor_id: int, hops: int) -> None:
        d = self._distances.setdefault(peer_pk, {})
        if neighbor_id not in d or hops < d[neighbor_id]:
            d[neighbor_id] = hops

    def select_next_hops(self, node: Node, frame: Frame) -> list[int]:
        # frame.payload first bytes encode the recipient pk in our unicast
        # envelope; we read it via the Node's helper below.
        recipient = _recipient_from_frame(frame)
        if recipient is None:
            return list(node.transport.neighbors())
        neighbors = node.transport.neighbors()
        d = self._distances.get(recipient, {})
        scored = [(d.get(n, 10_000), n) for n in neighbors]
        scored.sort()
        if not scored:
            return []
        best_score = scored[0][0]
        if best_score >= 10_000:
            return list(neighbors) if self.fallback_to_flood else []
        # forward to all neighbors with best score
        return [n for s, n in scored if s == best_score]


def _recipient_from_frame(frame: Frame) -> bytes | None:
    """Unicast envelope: first 32 bytes of payload are the recipient pk."""
    if len(frame.payload) < 32:
        return None
    return frame.payload[:32]
