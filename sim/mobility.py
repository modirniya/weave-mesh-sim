"""Mobility models (spec §6.3).

A Mobility provides `step(world, dt, rng)` which mutates positions in the
world. Scheduler arranges periodic invocation.
"""
from __future__ import annotations

import math
import random
from abc import ABC, abstractmethod
from dataclasses import dataclass

from sim.world import Position, World


class Mobility(ABC):
    @abstractmethod
    def step(self, world: World, dt: float, rng: random.Random) -> None: ...


class StaticMobility(Mobility):
    """Nodes do not move."""

    def step(self, world: World, dt: float, rng: random.Random) -> None:
        return None


@dataclass
class RandomWalkMobility(Mobility):
    speed_mps: float = 1.0  # average walking speed

    def step(self, world: World, dt: float, rng: random.Random) -> None:
        for nid in world.all_node_ids():
            pos = world.position(nid)
            angle = rng.uniform(0, 2 * math.pi)
            dist = self.speed_mps * dt
            nx = min(max(pos.x + math.cos(angle) * dist, 0.0), world.width)
            ny = min(max(pos.y + math.sin(angle) * dist, 0.0), world.height)
            world.move(nid, Position(nx, ny))


@dataclass
class PedestrianFlowMobility(Mobility):
    """All nodes drift toward a target line/heading at ~walking speed.

    Used for halftime concourse flow, post-event egress along corridors.
    """

    target_x: float | None = None
    target_y: float | None = None
    speed_mps: float = 1.2

    def step(self, world: World, dt: float, rng: random.Random) -> None:
        for nid in world.all_node_ids():
            pos = world.position(nid)
            tx = self.target_x if self.target_x is not None else pos.x
            ty = self.target_y if self.target_y is not None else pos.y
            dx, dy = tx - pos.x, ty - pos.y
            dist = math.hypot(dx, dy) or 1.0
            step_m = self.speed_mps * dt
            # add a small jitter so streams don't all collapse to a line
            jx = rng.uniform(-0.2, 0.2) * step_m
            jy = rng.uniform(-0.2, 0.2) * step_m
            nx = min(max(pos.x + dx / dist * step_m + jx, 0.0), world.width)
            ny = min(max(pos.y + dy / dist * step_m + jy, 0.0), world.height)
            world.move(nid, Position(nx, ny))


@dataclass
class ClusterFormationMobility(Mobility):
    """Nodes drift toward the nearest of a fixed set of hotspots."""

    hotspots: list[tuple[float, float]] = None  # type: ignore[assignment]
    speed_mps: float = 0.8

    def step(self, world: World, dt: float, rng: random.Random) -> None:
        if not self.hotspots:
            return
        for nid in world.all_node_ids():
            pos = world.position(nid)
            tx, ty = min(
                self.hotspots,
                key=lambda h: (h[0] - pos.x) ** 2 + (h[1] - pos.y) ** 2,
            )
            dx, dy = tx - pos.x, ty - pos.y
            dist = math.hypot(dx, dy)
            if dist < 1.0:
                continue
            step_m = self.speed_mps * dt
            nx = pos.x + dx / dist * step_m
            ny = pos.y + dy / dist * step_m
            world.move(nid, Position(nx, ny))


@dataclass
class EvacuationMobility(Mobility):
    """All nodes flow toward the nearest exit point."""

    exits: list[tuple[float, float]] = None  # type: ignore[assignment]
    speed_mps: float = 1.5

    def step(self, world: World, dt: float, rng: random.Random) -> None:
        if not self.exits:
            return
        for nid in world.all_node_ids():
            pos = world.position(nid)
            tx, ty = min(
                self.exits,
                key=lambda e: (e[0] - pos.x) ** 2 + (e[1] - pos.y) ** 2,
            )
            dx, dy = tx - pos.x, ty - pos.y
            dist = math.hypot(dx, dy)
            if dist < 0.5:
                continue
            step_m = self.speed_mps * dt
            world.move(nid, Position(pos.x + dx / dist * step_m, pos.y + dy / dist * step_m))


@dataclass
class ArrivalMobility(Mobility):
    """Spawns nodes at gates over a window then disperses them randomly.

    External scenario code is expected to call `spawn_due(world, now, rng)`
    each tick to actually create nodes (mobility itself only handles disperse).
    """

    speed_mps: float = 1.2

    def step(self, world: World, dt: float, rng: random.Random) -> None:
        # After spawn, behave like random walk until disperse target met.
        rw = RandomWalkMobility(speed_mps=self.speed_mps)
        rw.step(world, dt, rng)
