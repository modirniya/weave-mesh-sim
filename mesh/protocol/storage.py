"""Bounded LRU message store (spec §5.3)."""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass

from mesh.protocol.message import Frame


@dataclass
class StoredMessage:
    frame: Frame
    received_ms: int
    relay_count: int = 0


class MessageStore:
    def __init__(self, max_messages: int = 5000, ttl_seconds: float = 600.0) -> None:
        self._max = max_messages
        self._ttl_ms = int(ttl_seconds * 1000)
        self._store: OrderedDict[bytes, StoredMessage] = OrderedDict()
        # metrics
        self.evictions = 0
        self.expirations = 0

    def __contains__(self, msg_id: bytes) -> bool:
        return msg_id in self._store

    def __len__(self) -> int:
        return len(self._store)

    def add(self, frame: Frame, received_ms: int) -> StoredMessage:
        if frame.msg_id in self._store:
            sm = self._store[frame.msg_id]
            self._store.move_to_end(frame.msg_id)
            return sm
        sm = StoredMessage(frame=frame, received_ms=received_ms)
        self._store[frame.msg_id] = sm
        while len(self._store) > self._max:
            self._store.popitem(last=False)
            self.evictions += 1
        return sm

    def get(self, msg_id: bytes) -> StoredMessage | None:
        return self._store.get(msg_id)

    def all(self) -> list[StoredMessage]:
        return list(self._store.values())

    def expire(self, now_ms: int) -> int:
        """Remove messages older than ttl_seconds. Returns count expired."""
        cutoff = now_ms - self._ttl_ms
        expired = []
        for mid, sm in list(self._store.items()):
            if sm.received_ms < cutoff:
                expired.append(mid)
        for mid in expired:
            del self._store[mid]
            self.expirations += 1
        return len(expired)
