"""Abstract transport contract (spec §4).

Higher layers (Node, protocol) hold a Transport and never know whether it
is in-memory, Wi-Fi Aware, or a future real radio. The contract:

- Frames are opaque bytes — the transport does not parse them.
- Delivery is best-effort: frames may be lost, duplicated, or reordered.
- Neighbors are discovered asynchronously; the set may change over time.
- `broadcast(frame)` sends to every currently visible neighbor.
- `send(neighbor_id, frame)` sends to one specific neighbor (best-effort).
- The transport schedules deferred receive events via the simulator; nodes
  process incoming frames via `on_frame(node_id, frame)` callbacks.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable

FrameHandler = Callable[[bytes, "Transport"], None]
"""Signature for handlers: (frame_bytes, transport_that_received_it) -> None."""


class Transport(ABC):
    """Minimum surface every transport must provide."""

    @property
    @abstractmethod
    def local_id(self) -> int:
        """Stable identifier for this transport instance (== node id)."""

    @abstractmethod
    def neighbors(self) -> set[int]:
        """Currently visible neighbors (those that have been discovered)."""

    @abstractmethod
    def broadcast(self, frame: bytes) -> None:
        """Send to all current neighbors. Best-effort."""

    @abstractmethod
    def send(self, neighbor_id: int, frame: bytes) -> None:
        """Send to one neighbor. Best-effort; silently dropped if out of range."""

    @abstractmethod
    def on_frame(self, handler: FrameHandler) -> None:
        """Register a handler invoked when a frame is delivered to this node."""
