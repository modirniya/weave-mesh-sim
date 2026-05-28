"""2D world: node positions + range queries (spec §4, §6.1).

Spatial index: scipy.spatial.cKDTree, rebuilt lazily on position changes.
Obstacle line-of-sight is applied after the candidate set comes back from
the tree.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree


@dataclass(frozen=True)
class Position:
    x: float
    y: float

    def distance_to(self, other: Position) -> float:
        return math.hypot(self.x - other.x, self.y - other.y)


@dataclass(frozen=True)
class Obstacle:
    x0: float
    y0: float
    x1: float
    y1: float

    def blocks(self, a: Position, b: Position) -> bool:
        return _segment_intersects_rect(a, b, self)


def _segment_intersects_rect(a: Position, b: Position, r: Obstacle) -> bool:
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
        # spatial index — invalidated on any change
        self._tree: cKDTree | None = None
        self._tree_ids: list[int] = []

    # --- mutation ---------------------------------------------------------

    def add_node(self, node_id: int, position: Position) -> None:
        if node_id in self._positions:
            raise ValueError(f"node {node_id} already present")
        self._positions[node_id] = position
        self._invalidate()

    def remove_node(self, node_id: int) -> None:
        if self._positions.pop(node_id, None) is not None:
            self._invalidate()

    def move(self, node_id: int, position: Position) -> None:
        if node_id not in self._positions:
            raise KeyError(node_id)
        self._positions[node_id] = position
        self._invalidate()

    def _invalidate(self) -> None:
        self._tree = None

    def _rebuild(self) -> None:
        if not self._positions:
            self._tree = cKDTree(np.empty((0, 2)))
            self._tree_ids = []
            return
        ids = list(self._positions.keys())
        coords = np.fromiter(
            (v for nid in ids for v in (self._positions[nid].x, self._positions[nid].y)),
            dtype=float,
            count=2 * len(ids),
        ).reshape(-1, 2)
        self._tree = cKDTree(coords)
        self._tree_ids = ids

    # --- queries ----------------------------------------------------------

    def position(self, node_id: int) -> Position:
        return self._positions[node_id]

    def all_node_ids(self) -> list[int]:
        return list(self._positions.keys())

    def node_count(self) -> int:
        return len(self._positions)

    def has_line_of_sight(self, a: Position, b: Position) -> bool:
        return not any(o.blocks(a, b) for o in self.obstacles)

    def neighbors_of(self, node_id: int, max_range: float | None = None) -> set[int]:
        r = max_range if max_range is not None else self.range_m
        if node_id not in self._positions:
            return set()
        if self._tree is None:
            self._rebuild()
        assert self._tree is not None  # for type checkers
        me = self._positions[node_id]
        # KDTree returns candidate indices; we still filter by exact distance + LOS
        idxs = self._tree.query_ball_point([me.x, me.y], r)
        out: set[int] = set()
        for idx in idxs:
            other_id = self._tree_ids[idx]
            if other_id == node_id:
                continue
            if not self.obstacles or self.has_line_of_sight(me, self._positions[other_id]):
                out.add(other_id)
        return out
