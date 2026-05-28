"""Routing strategy interface (spec §5.4)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mesh.node import Node
    from mesh.protocol.message import Frame


class UnicastRouter(ABC):
    """Per-node routing policy. Decides whether to relay a unicast frame
    and (optionally) to which neighbors. Returning an empty iterable means
    'do not relay'."""

    @abstractmethod
    def select_next_hops(self, node: Node, frame: Frame) -> list[int]:
        """Pick zero or more neighbor ids to forward this frame to."""

    def observe_contact(self, node: Node, peer_pk: bytes, neighbor_id: int) -> None:
        """Hook for routers that learn from observed messages (e.g., gradient)."""
        # default: nothing
