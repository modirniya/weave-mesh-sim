"""Structured event log — single source of truth for 'no silent failures'.

Backed by an in-memory list per Logger instance. Scenarios pass their
Logger into the simulator; metrics + visualisation consume it.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Event:
    t: float  # simulated time, seconds
    kind: str
    node: int | None = None
    msg_id: str | None = None  # hex
    extra: dict[str, Any] = field(default_factory=dict)


class EventLog:
    def __init__(self) -> None:
        self._events: list[Event] = []

    def record(self, t: float, kind: str, node: int | None = None,
               msg_id: bytes | None = None, **extra: Any) -> None:
        self._events.append(
            Event(
                t=t,
                kind=kind,
                node=node,
                msg_id=msg_id.hex() if msg_id else None,
                extra=extra,
            )
        )

    def __iter__(self):
        return iter(self._events)

    def __len__(self) -> int:
        return len(self._events)

    def of_kind(self, kind: str) -> list[Event]:
        return [e for e in self._events if e.kind == kind]

    def to_jsonl(self) -> str:
        return "\n".join(json.dumps(asdict(e)) for e in self._events)
