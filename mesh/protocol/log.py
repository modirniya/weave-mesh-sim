"""Structured event log — single source of truth for 'no silent failures'.

Backed by an in-memory list per Logger instance. Scenarios pass their
Logger into the simulator; metrics + visualisation consume it.

Event kinds are versioned (see `mesh/protocol/event_schema.py`). The
schema version is exposed here as `SCHEMA_VERSION` so consumers (metrics
exports, Kotlin parity oracles) can detect incompatible changes.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from mesh.protocol.event_schema import (
    CANONICAL_EVENT_KINDS,
    EVENT_SCHEMA_VERSION as SCHEMA_VERSION,
)


@dataclass
class Event:
    t: float  # simulated time, seconds
    kind: str
    node: int | None = None
    msg_id: str | None = None  # hex
    extra: dict[str, Any] = field(default_factory=dict)


class EventLog:
    schema_version = SCHEMA_VERSION

    def __init__(self, validate_kinds: bool = False) -> None:
        """If `validate_kinds=True`, recording an unregistered event kind raises.

        Defaults to False so legitimate scenario code is never blocked; the
        test suite (`tests/test_event_schema.py`) enables strict validation
        across the whole scenario corpus to catch drift.
        """
        self._events: list[Event] = []
        self._validate = validate_kinds

    def record(self, t: float, kind: str, node: int | None = None,
               msg_id: bytes | None = None, **extra: Any) -> None:
        if self._validate and kind not in CANONICAL_EVENT_KINDS:
            raise ValueError(
                f"event kind {kind!r} is not in CANONICAL_EVENT_KINDS — "
                f"register it in mesh/protocol/event_schema.py first"
            )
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
