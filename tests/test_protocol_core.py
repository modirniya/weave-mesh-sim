"""Phase 4 tests: message wire format, dedup, storage, gossip policy, node behaviour."""
from __future__ import annotations

import random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mesh.crypto import Identity
from mesh.crypto.identity import PUBKEY_LEN
from mesh.node import Node, NodeConfig
from mesh.protocol import (
    BloomDedup,
    EventLog,
    FLAG_SIGNED,
    Frame,
    GossipConfig,
    GossipPolicy,
    KIND_BROADCAST,
    MessageStore,
    parse,
)
from mesh.transport import SimulatedTransport
from sim.channel import Channel, ChannelConfig
from sim.scheduler import Scheduler
from sim.world import Position, World


# --- wire format ------------------------------------------------------------


def _mk_frame(payload=b"hi", ttl=8) -> Frame:
    return Frame(
        kind=KIND_BROADCAST,
        ttl=ttl,
        flags=FLAG_SIGNED,
        hop_count=0,
        pow_bits=0,
        sender_pk=b"\x00" * PUBKEY_LEN,
        msg_id=b"\xaa" * 16,
        nonce=b"\x01" * 16,
        created_ms=0,
        payload=payload,
    )


def test_frame_roundtrip():
    f = _mk_frame()
    sig = b"\x33" * 64
    fs = f.with_(signature=sig)
    parsed = parse(fs.to_bytes())
    assert parsed.payload == b"hi"
    assert parsed.ttl == 8
    assert parsed.signature == sig


def test_frame_rejects_bad_magic():
    f = _mk_frame()
    buf = bytearray(f.with_(signature=b"\x00" * 64).to_bytes())
    buf[0] = 0xDE
    with pytest.raises(ValueError):
        parse(bytes(buf))


def test_frame_rejects_truncated():
    with pytest.raises(ValueError):
        parse(b"\x00" * 10)


@settings(max_examples=50, deadline=None)
@given(payload=st.binary(min_size=0, max_size=512), ttl=st.integers(0, 255))
def test_property_frame_roundtrip(payload, ttl):
    f = _mk_frame(payload=payload, ttl=ttl)
    f = f.with_(signature=b"\x77" * 64)
    parsed = parse(f.to_bytes())
    assert parsed.payload == payload
    assert parsed.ttl == ttl


# --- dedup ------------------------------------------------------------------


def test_dedup_first_seen_returns_false_then_true():
    d = BloomDedup(capacity=1000)
    assert d.seen(b"a") is False
    assert d.seen(b"a") is True


def test_dedup_no_false_negatives_under_capacity():
    d = BloomDedup(capacity=2000, false_positive_rate=0.001)
    keys = [i.to_bytes(4, "big") for i in range(1500)]
    for k in keys:
        d.seen(k)
    # Every key we added is now seen.
    for k in keys:
        assert d.seen(k) is True


def test_dedup_false_positive_rate_under_ceiling():
    d = BloomDedup(capacity=5000, false_positive_rate=0.01)
    rng = random.Random(0)
    # add 1000 random keys
    added = {bytes(rng.randrange(256) for _ in range(8)) for _ in range(1000)}
    for k in added:
        d.seen(k)
    # query 5000 unseen keys
    fps = 0
    for _ in range(5000):
        k = bytes(rng.randrange(256) for _ in range(8))
        if k in added:
            continue
        if d.seen(k):
            fps += 1
    assert fps < 200  # well under configured rate at this scale


# --- storage ----------------------------------------------------------------


def test_message_store_lru_eviction():
    s = MessageStore(max_messages=3)
    frames = [_mk_frame(payload=b"p%d" % i).with_(msg_id=bytes([i]) + b"\x00" * 15) for i in range(5)]
    for f in frames:
        s.add(f, received_ms=0)
    assert len(s) == 3
    assert s.evictions == 2
    # oldest two evicted
    assert frames[0].msg_id not in s
    assert frames[1].msg_id not in s


def test_message_store_expiry():
    s = MessageStore(max_messages=100, ttl_seconds=1.0)
    f = _mk_frame().with_(msg_id=b"\x01" * 16)
    s.add(f, received_ms=0)
    n = s.expire(now_ms=2000)
    assert n == 1
    assert f.msg_id not in s


# --- gossip policy ----------------------------------------------------------


def test_gossip_suppresses_after_threshold():
    p = GossipPolicy(GossipConfig(rebroadcast_probability=1.0, suppression_counter=2), random.Random(0))
    assert p.should_rebroadcast(heard_count=1, ttl_left=5) is True
    assert p.should_rebroadcast(heard_count=2, ttl_left=5) is True
    assert p.should_rebroadcast(heard_count=3, ttl_left=5) is False


def test_gossip_terminates_at_ttl_zero():
    p = GossipPolicy(GossipConfig(rebroadcast_probability=1.0), random.Random(0))
    assert p.should_rebroadcast(heard_count=1, ttl_left=0) is False


# --- Node integration -------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_registry():
    SimulatedTransport.reset_registry()
    yield
    SimulatedTransport.reset_registry()


def _build_pair(distance: float = 20.0, seed: int = 0, log: EventLog | None = None):
    sched = Scheduler()
    rng = random.Random(seed)
    ch = Channel(
        ChannelConfig(loss_prob=0.0, discovery_latency_ms=0.0, base_latency_ms=10.0, jitter_latency_ms=0.0),
        rng,
    )
    world = World(200, 200, range_m=50.0)
    world.add_node(1, Position(0, 0))
    world.add_node(2, Position(distance, 0))
    t1 = SimulatedTransport(1, world, ch, sched)
    t2 = SimulatedTransport(2, world, ch, sched)
    n1 = Node(1, Identity.generate(b"\x01" * 32), t1, rng=random.Random(1),
              event_log=log, time_source=lambda: sched.now)
    n2 = Node(2, Identity.generate(b"\x02" * 32), t2, rng=random.Random(2),
              event_log=log, time_source=lambda: sched.now)
    # prime discovery
    t1.neighbors(); t2.neighbors()
    sched.run_until(0.5)
    return sched, n1, n2


def test_node_two_node_broadcast_delivers():
    log = EventLog()
    sched, n1, n2 = _build_pair(log=log)
    received = []
    n2.on_message(lambda f: received.append(f.payload))
    n1.publish(b"hello mesh")
    sched.run_until(2.0)
    assert received == [b"hello mesh"]


def test_node_chain_relay_three_nodes():
    sched = Scheduler()
    rng = random.Random(0)
    ch = Channel(ChannelConfig(loss_prob=0.0, discovery_latency_ms=0.0, base_latency_ms=10.0, jitter_latency_ms=0.0), rng)
    world = World(200, 200, range_m=30.0)
    world.add_node(1, Position(0, 0))
    world.add_node(2, Position(25, 0))
    world.add_node(3, Position(50, 0))
    transports = [SimulatedTransport(i, world, ch, sched) for i in (1, 2, 3)]
    nodes = [
        Node(i, Identity.generate(bytes([i]) * 32), t, rng=random.Random(i),
             config=NodeConfig(gossip=GossipConfig(rebroadcast_probability=1.0, suppression_counter=10)),
             time_source=lambda: sched.now)
        for i, t in zip((1, 2, 3), transports, strict=True)
    ]
    received_3: list[bytes] = []
    nodes[2].on_message(lambda f: received_3.append(f.payload))
    for t in transports:
        t.neighbors()
    sched.run_until(0.5)
    nodes[0].publish(b"chain")
    sched.run_until(5.0)
    assert received_3 == [b"chain"]


def test_node_rejects_bad_signature():
    log = EventLog()
    sched, n1, n2 = _build_pair(log=log)
    received = []
    n2.on_message(lambda f: received.append(f))
    # craft a frame signed by a third identity claiming to be n1
    impostor = Identity.generate(b"\x99" * 32)
    f = Frame(
        kind=KIND_BROADCAST, ttl=8, flags=FLAG_SIGNED, hop_count=0, pow_bits=0,
        sender_pk=n1.identity.public_bytes,
        msg_id=b"\xee" * 16, nonce=b"\x00" * 16, created_ms=0, payload=b"forged",
    )
    f = f.with_(signature=impostor.sign(f.signing_bytes()))
    n2.transport.on_frame  # ensure handler installed
    # Inject directly via simulated transport's frame handler
    n2._on_frame(f.to_bytes(), n2.transport)  # type: ignore[arg-type]
    assert received == []
    assert any(e.kind == "drop_bad_signature" for e in log)


def test_node_no_peers_graceful():
    log = EventLog()
    sched = Scheduler()
    rng = random.Random(0)
    ch = Channel(ChannelConfig(loss_prob=0.0), rng)
    world = World(200, 200, range_m=50.0)
    world.add_node(1, Position(0, 0))
    t = SimulatedTransport(1, world, ch, sched)
    n = Node(1, Identity.generate(b"\x01" * 32), t, event_log=log,
             time_source=lambda: sched.now)
    n.publish(b"hello void")  # nobody hears it; must not crash
    sched.run_until(1.0)
    assert any(e.kind == "publish" for e in log)


def test_node_dedup_prevents_double_delivery_to_app():
    sched, n1, n2 = _build_pair()
    received = []
    n2.on_message(lambda f: received.append(f.payload))
    f = n1.publish(b"once")
    # manually inject the same frame again
    n2._on_frame(f.to_bytes(), n2.transport)  # type: ignore[arg-type]
    sched.run_until(2.0)
    assert received == [b"once"]  # only delivered once


# --- protocol invariants (Hypothesis) --------------------------------------


@settings(max_examples=10, deadline=None)
@given(seed=st.integers(0, 1000))
def test_property_ttl_terminates(seed: int):
    """No matter the seed, TTL=N terminates within N hops in a chain."""
    SimulatedTransport.reset_registry()
    sched = Scheduler()
    rng = random.Random(seed)
    ch = Channel(ChannelConfig(loss_prob=0.0, discovery_latency_ms=0.0, base_latency_ms=5.0, jitter_latency_ms=5.0), rng)
    N = 6
    world = World(N * 30, 100, range_m=30.0)
    for i in range(N):
        world.add_node(i, Position(i * 25, 50))
    log = EventLog()
    transports = [SimulatedTransport(i, world, ch, sched) for i in range(N)]
    nodes = [
        Node(i, Identity.generate(bytes([i + 1]) * 32), t, rng=random.Random(seed + i),
             config=NodeConfig(gossip=GossipConfig(initial_ttl=4, rebroadcast_probability=1.0, suppression_counter=10)),
             event_log=log, time_source=lambda: sched.now)
        for i, t in enumerate(transports)
    ]
    for t in transports:
        t.neighbors()
    sched.run_until(0.5)
    nodes[0].publish(b"x")
    sched.run_until(10.0)
    # max hop_count across all relay/receive events <= initial_ttl
    max_hop = max((e.extra.get("hop", 0) for e in log if e.kind in ("relay", "receive_new")), default=0)
    assert max_hop <= 4
