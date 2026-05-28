"""2D world: node positions + range queries (spec §4, §6.1).

Phase 2 uses a brute-force neighbor scan. Phase 3 swaps in a KDTree.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Position:
    x: float
    y: float

    def distance_to(self, other: Position) -> float:
        return math.hypot(self.x - other.x, self.y - other.y)


@dataclass(frozen=True)
class Obstacle:
    """Axis-aligned rectangle that blocks line-of-sight (spec §6.1)."""

    x0: float
    y0: float
    x1: float
    y1: float

    def blocks(self, a: Position, b: Position) -> bool:
        return _segment_intersects_rect(a, b, self)


def _segment_intersects_rect(a: Position, b: Position, r: Obstacle) -> bool:
    # Liang-Barsky clipping
    dx, dy = b.x - a.x, b.y - a.y
    p = [-dx, dx, -dy, dy]
    q = [a.x - r.x0, r.x1 - a.x, a.y - r.y0, r.y1 - a.y]
    u1, u2 = 0.0, 1.0
    for pi, qi in zip(p, q, strict=True):
        if pi == 0:
            if qi < 0:
                return False
        else:
            t = qi / pi
            if pi < 0:
                u1 = max(u1, t)
            else:
                u2 = min(u2, t)
            if u1 > u2:
                return False
    return True


class World:
    def __init__(
        self,
        width: float,
        height: float,
        range_m: float = 50.0,
        obstacles: list[Obstacle] | None = None,
    ) -> None:
        self.width = width
        self.height = height
        self.range_m = range_m
        self.obstacles: list[Obstacle] = list(obstacles or [])
        self._positions: dict[int, Position] = {}

    def add_node(self, node_id: int, position: Position) -> None:
        if node_id in self._positions:
            raise ValueError(f"node {node_id} already present")
        self._positions[node_id] = position

    def remove_node(self, node_id: int) -> None:
        self._positions.pop(node_id, None)

    def move(self, node_id: int, position: Position) -> None:
        if node_id not in self._positions:
            raise KeyError(node_id)
        self._positions[node_id] = position

    def position(self, node_id: int) -> Position:
        return self._positions[node_id]

    def all_node_ids(self) -> list[int]:
        return list(self._positions.keys())

    def has_line_of_sight(self, a: Position, b: Position) -> bool:
        return not any(o.blocks(a, b) for o in self.obstacles)

    def neighbors_of(self, node_id: int, max_range: float | None = None) -> set[int]:
        """Return ids of all nodes within `max_range` of `node_id` with LOS."""
        r = max_range if max_range is not None else self.range_m
        if node_id not in self._positions:
            return set()
        me = self._positions[node_id]
        out: set[int] = set()
        for other_id, pos in self._positions.items():
            if other_id == node_id:
                continue
            if me.distance_to(pos) > r:
                continue
            if not self.has_line_of_sight(me, pos):
                continue
            out.add(other_id)
        return out

    def node_count(self) -> int:
        return len(self._positions)
