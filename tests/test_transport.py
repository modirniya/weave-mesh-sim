"""Phase 2 transport tests: abstract contract + simulated transport behavior."""
from __future__ import annotations

import random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mesh.transport import SimulatedTransport, Transport
from mesh.transport.base import Transport as TransportBase
from sim.channel import Channel, ChannelConfig
from sim.scheduler import Scheduler
from sim.world import Obstacle, Position, World


@pytest.fixture(autouse=True)
def _reset_registry():
    SimulatedTransport.reset_registry()
    yield
    SimulatedTransport.reset_registry()


def _make(seed: int = 0, loss: float = 0.0, jitter: float = 0.0):
    sched = Scheduler()
    rng = random.Random(seed)
    ch = Channel(
        ChannelConfig(base_latency_ms=10.0, jitter_latency_ms=jitter, loss_prob=loss, discovery_latency_ms=0.0),
        rng,
    )
    world = World(200, 200, range_m=50.0)
    return sched, ch, world


# --- Abstract contract ------------------------------------------------------


def test_transport_is_abstract():
    with pytest.raises(TypeError):
        TransportBase()  # type: ignore[abstract]


def test_simulated_transport_implements_contract():
    assert issubclass(SimulatedTransport, Transport)


# --- Discovery / neighbors --------------------------------------------------


def test_two_in_range_discover_each_other():
    sched, ch, world = _make()
    world.add_node(1, Position(0, 0))
    world.add_node(2, Position(20, 0))
    a = SimulatedTransport(1, world, ch, sched)
    b = SimulatedTransport(2, world, ch, sched)
    a.neighbors(); b.neighbors()  # trigger discovery scheduling
    sched.run_until(1.0)
    assert 2 in a.neighbors()
    assert 1 in b.neighbors()


def test_out_of_range_invisible():
    sched, ch, world = _make()
    world.add_node(1, Position(0, 0))
    world.add_node(2, Position(200, 0))
    a = SimulatedTransport(1, world, ch, sched)
    SimulatedTransport(2, world, ch, sched)
    sched.run_until(1.0)
    assert a.neighbors() == set()


def test_obstacle_blocks_los():
    sched = Scheduler()
    rng = random.Random(0)
    ch = Channel(ChannelConfig(loss_prob=0.0, discovery_latency_ms=0.0), rng)
    world = World(200, 200, range_m=50.0, obstacles=[Obstacle(10, -5, 15, 5)])
    world.add_node(1, Position(0, 0))
    world.add_node(2, Position(30, 0))
    a = SimulatedTransport(1, world, ch, sched)
    b = SimulatedTransport(2, world, ch, sched)
    sched.run_until(1.0)
    assert a.neighbors() == set()
    assert b.neighbors() == set()


# --- Delivery ---------------------------------------------------------------


def test_broadcast_reaches_in_range_neighbor():
    sched, ch, world = _make()
    world.add_node(1, Position(0, 0))
    world.add_node(2, Position(20, 0))
    a = SimulatedTransport(1, world, ch, sched)
    b = SimulatedTransport(2, world, ch, sched)
    received: list[bytes] = []
    b.on_frame(lambda frame, t: received.append(frame))
    # first prime discovery
    a.neighbors(); b.neighbors(); sched.run_until(0.5)
    a.broadcast(b"hello")
    sched.run_until(1.0)
    assert received == [b"hello"]


def test_broadcast_skips_out_of_range():
    sched, ch, world = _make()
    world.add_node(1, Position(0, 0))
    world.add_node(2, Position(200, 0))
    a = SimulatedTransport(1, world, ch, sched)
    b = SimulatedTransport(2, world, ch, sched)
    received: list[bytes] = []
    b.on_frame(lambda f, t: received.append(f))
    a.broadcast(b"hi")
    sched.run_until(1.0)
    assert received == []


def test_send_to_neighbor_delivers():
    sched, ch, world = _make()
    world.add_node(1, Position(0, 0))
    world.add_node(2, Position(20, 0))
    a = SimulatedTransport(1, world, ch, sched)
    b = SimulatedTransport(2, world, ch, sched)
    out: list[bytes] = []
    b.on_frame(lambda f, t: out.append(f))
    a.neighbors(); b.neighbors(); sched.run_until(0.5)
    a.send(2, b"unicast")
    sched.run_until(1.0)
    assert out == [b"unicast"]


def test_send_silently_dropped_if_out_of_range():
    sched, ch, world = _make()
    world.add_node(1, Position(0, 0))
    world.add_node(2, Position(200, 0))
    a = SimulatedTransport(1, world, ch, sched)
    b = SimulatedTransport(2, world, ch, sched)
    out: list[bytes] = []
    b.on_frame(lambda f, t: out.append(f))
    a.send(2, b"unicast")
    sched.run_until(1.0)
    assert out == []


# --- Determinism ------------------------------------------------------------


def _run_pair(seed: int, jitter_ms: float) -> tuple[int, float]:
    sched = Scheduler()
    rng = random.Random(seed)
    ch = Channel(
        ChannelConfig(base_latency_ms=10.0, jitter_latency_ms=jitter_ms, loss_prob=0.0, discovery_latency_ms=0.0),
        rng,
    )
    world = World(200, 200, range_m=50.0)
    world.add_node(1, Position(0, 0))
    world.add_node(2, Position(20, 0))
    a = SimulatedTransport(1, world, ch, sched)
    b = SimulatedTransport(2, world, ch, sched)
    received: list[float] = []
    b.on_frame(lambda f, t: received.append(sched.now))
    a.neighbors(); b.neighbors(); sched.run_until(0.5)
    for i in range(5):
        sched.schedule(0.01 * i, lambda i=i: a.broadcast(f"m{i}".encode()))
    sched.run_until(5.0)
    return len(received), sum(received)


def test_determinism_same_seed_identical_results():
    a = _run_pair(seed=42, jitter_ms=200.0)
    b = _run_pair(seed=42, jitter_ms=200.0)
    assert a == b
    SimulatedTransport.reset_registry()


def test_determinism_different_seed_differs():
    a = _run_pair(seed=1, jitter_ms=200.0)
    SimulatedTransport.reset_registry()
    b = _run_pair(seed=2, jitter_ms=200.0)
    assert a != b


# --- Property: discovery is symmetric ---------------------------------------


@settings(max_examples=30, deadline=None)
@given(
    pts=st.lists(
        st.tuples(st.floats(0, 200), st.floats(0, 200)),
        min_size=2,
        max_size=10,
    )
)
def test_property_discovery_is_symmetric(pts):
    SimulatedTransport.reset_registry()
    sched, ch, world = _make()
    transports = []
    for i, (x, y) in enumerate(pts):
        world.add_node(i, Position(x, y))
        transports.append(SimulatedTransport(i, world, ch, sched))
    for t in transports:
        t.neighbors()
    sched.run_until(1.0)
    # symmetry: i sees j iff j sees i
    for i, ti in enumerate(transports):
        for j, tj in enumerate(transports):
            if i == j:
                continue
            assert (j in ti.neighbors()) == (i in tj.neighbors())
