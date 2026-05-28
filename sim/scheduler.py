"""Discrete-event scheduler (spec §14, ADR 002).

A minimal priority-queue scheduler. Time is a float (seconds, simulated).
Events with equal time fire in insertion order (FIFO tie-break) so that
runs are deterministic for a given seed.
"""
from __future__ import annotations

import heapq
import itertools
from dataclasses import dataclass, field
from typing import Callable


@dataclass(order=True)
class _Event:
    time: float
    seq: int
    callback: Callable[[], None] = field(compare=False)


class Scheduler:
    def __init__(self) -> None:
        self._heap: list[_Event] = []
        self._now: float = 0.0
        self._counter = itertools.count()
        self._stopped = False

    @property
    def now(self) -> float:
        return self._now

    def schedule(self, delay: float, callback: Callable[[], None]) -> None:
        if delay < 0:
            raise ValueError("delay must be non-negative")
        heapq.heappush(
            self._heap,
            _Event(self._now + delay, next(self._counter), callback),
        )

    def schedule_at(self, when: float, callback: Callable[[], None]) -> None:
        if when < self._now:
            raise ValueError("cannot schedule in the past")
        heapq.heappush(self._heap, _Event(when, next(self._counter), callback))

    def stop(self) -> None:
        self._stopped = True

    def run_until(self, deadline: float) -> None:
        """Run all events with time <= deadline."""
        while self._heap and self._heap[0].time <= deadline and not self._stopped:
            ev = heapq.heappop(self._heap)
            self._now = ev.time
            ev.callback()
        if not self._stopped:
            self._now = max(self._now, deadline)
        self._stopped = False

    def run(self) -> None:
        """Run all pending events to exhaustion."""
        while self._heap and not self._stopped:
            ev = heapq.heappop(self._heap)
            self._now = ev.time
            ev.callback()
        self._stopped = False

    def pending(self) -> int:
        return len(self._heap)
