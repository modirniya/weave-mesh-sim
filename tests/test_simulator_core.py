"""Phase 3 tests: scheduler, world (KDTree), channel statistics, mobility."""
from __future__ import annotations

import random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from sim.channel import Channel, ChannelConfig
from sim.mobility import (
    ClusterFormationMobility,
    EvacuationMobility,
    PedestrianFlowMobility,
    RandomWalkMobility,
    StaticMobility,
)
from sim.scheduler import Scheduler
from sim.world import Obstacle, Position, World


# --- Scheduler --------------------------------------------------------------


def test_scheduler_orders_by_time():
    s = Scheduler()
    out = []
    s.schedule(2.0, lambda: out.append("b"))
    s.schedule(1.0, lambda: out.append("a"))
    s.schedule(3.0, lambda: out.append("c"))
    s.run()
    assert out == ["a", "b", "c"]


def test_scheduler_fifo_tiebreak():
    s = Scheduler()
    out = []
    for i in range(5):
        s.schedule(1.0, lambda i=i: out.append(i))
    s.run()
    assert out == [0, 1, 2, 3, 4]


def test_scheduler_run_until_partial():
    s = Scheduler()
    out = []
    s.schedule(1.0, lambda: out.append("a"))
    s.schedule(3.0, lambda: out.append("b"))
    s.run_until(2.0)
    assert out == ["a"]
    assert s.now == 2.0
    s.run_until(5.0)
    assert out == ["a", "b"]


def test_scheduler_rejects_negative_delay():
    s = Scheduler()
    with pytest.raises(ValueError):
        s.schedule(-0.1, lambda: None)


def test_scheduler_determinism_with_chained_events():
    def run(seed: int) -> list[int]:
        s = Scheduler()
        out = []
        rng = random.Random(seed)
        for i in range(20):
            s.schedule(rng.uniform(0, 1), lambda i=i: out.append(i))
        s.run()
        return out

    assert run(7) == run(7)


# --- World (KDTree) --------------------------------------------------------


def test_world_neighbors_basic():
    w = World(100, 100, range_m=10.0)
    w.add_node(1, Position(0, 0))
    w.add_node(2, Position(5, 0))
    w.add_node(3, Position(50, 50))
    assert w.neighbors_of(1) == {2}
    assert w.neighbors_of(2) == {1}
    assert w.neighbors_of(3) == set()


def test_world_kdtree_matches_brute_force():
    rng = random.Random(123)
    w = World(200, 200, range_m=30.0)
    pts = [(rng.uniform(0, 200), rng.uniform(0, 200)) for _ in range(50)]
    for i, (x, y) in enumerate(pts):
        w.add_node(i, Position(x, y))
    # brute force
    for i in range(50):
        expected = {
            j
            for j in range(50)
            if i != j and Position(*pts[i]).distance_to(Position(*pts[j])) <= 30.0
        }
        assert w.neighbors_of(i) == expected


def test_world_move_updates_index():
    w = World(100, 100, range_m=10.0)
    w.add_node(1, Position(0, 0))
    w.add_node(2, Position(20, 0))
    assert w.neighbors_of(1) == set()
    w.move(2, Position(5, 0))
    assert w.neighbors_of(1) == {2}


def test_world_obstacles_block():
    obstacles = [Obstacle(4, -5, 6, 5)]
    w = World(100, 100, range_m=20.0, obstacles=obstacles)
    w.add_node(1, Position(0, 0))
    w.add_node(2, Position(10, 0))
    assert w.neighbors_of(1) == set()


# --- Channel statistical properties ----------------------------------------


def test_channel_loss_rate_matches_config():
    rng = random.Random(42)
    ch = Channel(ChannelConfig(loss_prob=0.10, density_loss_scale=0.0), rng)
    drops = sum(1 for _ in range(10_000) if ch.should_drop(neighbor_density=1, concurrent_tx=0))
    assert 800 <= drops <= 1200  # 10% +/- 2pp at this N


def test_channel_collisions_under_contention():
    rng = random.Random(0)
    ch = Channel(
        ChannelConfig(loss_prob=0.0, mac_contention_threshold=2, mac_collision_prob=0.5),
        rng,
    )
    drops = sum(1 for _ in range(2000) if ch.should_drop(neighbor_density=1, concurrent_tx=5))
    assert drops > 1000  # heavy loss under contention


def test_channel_latency_distribution_bounded():
    rng = random.Random(0)
    ch = Channel(ChannelConfig(base_latency_ms=50, jitter_latency_ms=100), rng)
    samples = [ch.sample_latency_s() for _ in range(2000)]
    assert min(samples) >= 0.050
    assert max(samples) <= 0.151


# --- Mobility --------------------------------------------------------------


def test_static_mobility_preserves_positions():
    w = World(100, 100)
    w.add_node(1, Position(10, 10))
    StaticMobility().step(w, dt=1.0, rng=random.Random(0))
    assert w.position(1) == Position(10, 10)


def test_random_walk_respects_bounds():
    w = World(100, 100)
    for i in range(10):
        w.add_node(i, Position(5, 5))
    rw = RandomWalkMobility(speed_mps=50.0)
    rng = random.Random(0)
    for _ in range(20):
        rw.step(w, dt=1.0, rng=rng)
    for i in range(10):
        p = w.position(i)
        assert 0 <= p.x <= 100
        assert 0 <= p.y <= 100


def test_random_walk_seed_reproducibility():
    def run(seed: int):
        w = World(100, 100)
        for i in range(5):
            w.add_node(i, Position(50, 50))
        rng = random.Random(seed)
        rw = RandomWalkMobility(speed_mps=5.0)
        for _ in range(10):
            rw.step(w, dt=1.0, rng=rng)
        return [(w.position(i).x, w.position(i).y) for i in range(5)]

    assert run(123) == run(123)


def test_evacuation_reduces_distance_to_exit():
    w = World(100, 100)
    for i in range(20):
        w.add_node(i, Position(50, 50))
    ev = EvacuationMobility(exits=[(0, 0)], speed_mps=5.0)
    rng = random.Random(0)
    initial = sum(w.position(i).distance_to(Position(0, 0)) for i in range(20))
    for _ in range(5):
        ev.step(w, dt=1.0, rng=rng)
    final = sum(w.position(i).distance_to(Position(0, 0)) for i in range(20))
    assert final < initial


def test_pedestrian_flow_moves_toward_target():
    w = World(100, 100)
    w.add_node(1, Position(10, 10))
    flow = PedestrianFlowMobility(target_x=90, target_y=90, speed_mps=10.0)
    flow.step(w, dt=1.0, rng=random.Random(0))
    p = w.position(1)
    assert p.x > 10 and p.y > 10


def test_cluster_formation_gathers_at_hotspots():
    w = World(100, 100)
    w.add_node(1, Position(10, 10))
    w.add_node(2, Position(90, 90))
    c = ClusterFormationMobility(hotspots=[(50, 50)], speed_mps=5.0)
    rng = random.Random(0)
    for _ in range(5):
        c.step(w, dt=1.0, rng=rng)
    assert w.position(1).distance_to(Position(50, 50)) < Position(10, 10).distance_to(Position(50, 50))
    assert w.position(2).distance_to(Position(50, 50)) < Position(90, 90).distance_to(Position(50, 50))


# --- Determinism end-to-end ------------------------------------------------


@settings(max_examples=20, deadline=None)
@given(seed=st.integers(min_value=0, max_value=10_000))
def test_full_world_run_determinism(seed: int):
    def run() -> list[tuple[float, float]]:
        s = Scheduler()
        rng = random.Random(seed)
        w = World(200, 200, range_m=20.0)
        for i in range(20):
            w.add_node(i, Position(rng.uniform(0, 200), rng.uniform(0, 200)))
        mob = RandomWalkMobility(speed_mps=3.0)
        s.schedule(0.5, lambda: mob.step(w, 0.5, rng))
        s.run_until(5.0)
        return [(w.position(i).x, w.position(i).y) for i in range(20)]

    assert run() == run()
