"""Phase 14: each adversary actually performs its misbehavior."""
from __future__ import annotations

import random

import pytest

from mesh.adversary import (
    BandwidthFlooderNode,
    BlackHoleNode,
    EclipseAttackerNode,
    ForgeryAttackerNode,
    GrayHoleNode,
    HonestButCuriousNode,
    ReplayAttackerNode,
    SpammerNode,
    SybilAttacker,
)
from mesh.crypto import Identity
from mesh.node import Node, NodeConfig
from mesh.protocol import EventLog, GossipConfig
from mesh.transport import SimulatedTransport
from sim.channel import Channel, ChannelConfig
from sim.scheduler import Scheduler
from sim.world import Position, World


@pytest.fixture(autouse=True)
def _reset():
    SimulatedTransport.reset_registry()
    yield
    SimulatedTransport.reset_registry()


def _ctx(seed: int = 0):
    sched = Scheduler()
    rng = random.Random(seed)
    ch = Channel(ChannelConfig(loss_prob=0.0, discovery_latency_ms=0.0,
                               base_latency_ms=10.0, jitter_latency_ms=0.0,
                               mac_contention_threshold=50, mac_collision_prob=0.0), rng)
    world = World(200, 200, range_m=40.0)
    log = EventLog()
    return sched, ch, world, log


def _make_node(klass, nid, pos, sched, ch, world, log, seed_byte, **kwargs):
    world.add_node(nid, pos)
    t = SimulatedTransport(nid, world, ch, sched)
    return klass(nid, Identity.generate(bytes([seed_byte]) * 32), t,
                 config=NodeConfig(
                     gossip=GossipConfig(rebroadcast_probability=1.0, suppression_counter=10, initial_ttl=10),
                     antiabuse=None),
                 rng=random.Random(seed_byte),
                 event_log=log,
                 time_source=lambda s=sched: s.now,
                 **kwargs)


# 14.1 Sybil
def test_sybil_spawns_distinct_identities():
    sched, ch, world, log = _ctx(1)
    world.add_node(0, Position(100, 100))
    SimulatedTransport(0, world, ch, sched)
    s = SybilAttacker(operator_seed=b"\xff")
    nodes = s.spawn(
        n=10, starting_id=1, world=world,
        position_of=lambda i: Position(50 + i * 5, 100),
        channel=ch, sched=sched, log=log,
    )
    pks = {n.identity.public_bytes for n in nodes}
    assert len(pks) == 10


# 14.2 Spammer
def test_spammer_publishes_at_rate():
    sched, ch, world, log = _ctx(2)
    spam = _make_node(SpammerNode, 1, Position(100, 100), sched, ch, world, log, 1,
                      rate_hz=20.0, payload=b"S")
    spam.start(until_s=1.0)
    sched.run_until(1.5)
    pubs = sum(1 for e in log if e.kind == "publish" and e.node == 1)
    assert pubs >= 15


# 14.3 Eclipse
def test_eclipse_blocks_relays_from_victim_only():
    sched, ch, world, log = _ctx(3)
    victim = _make_node(Node, 0, Position(0, 100), sched, ch, world, log, 0)
    attacker = _make_node(EclipseAttackerNode, 1, Position(30, 100), sched, ch, world, log, 1)
    attacker.add_victim(victim.identity.public_bytes)
    other = _make_node(Node, 2, Position(60, 100), sched, ch, world, log, 2)
    received = []
    other.on_message(lambda f: received.append(f.payload))
    for t in (victim.transport, attacker.transport, other.transport):
        t.neighbors()
    sched.run_until(0.5)
    # Message from victim should be eclipse-dropped at attacker
    victim.publish(b"victim msg")
    sched.run_until(2.0)
    assert any(e.kind == "eclipse_drop" for e in log)
    # Message from a non-victim should still pass
    other_sender = _make_node(Node, 3, Position(0, 100), sched, ch, world, log, 3)
    for t in (other_sender.transport, attacker.transport, other.transport):
        t.neighbors()
    sched.run_until(2.5)
    received.clear()
    other_sender.publish(b"non-victim msg")
    sched.run_until(4.0)
    assert any(p == b"non-victim msg" for p in received)


# 14.4 Black hole
def test_blackhole_never_relays():
    sched, ch, world, log = _ctx(4)
    sender = _make_node(Node, 0, Position(0, 100), sched, ch, world, log, 0)
    bh = _make_node(BlackHoleNode, 1, Position(30, 100), sched, ch, world, log, 1)
    sink = _make_node(Node, 2, Position(60, 100), sched, ch, world, log, 2)
    for t in (sender.transport, bh.transport, sink.transport):
        t.neighbors()
    sched.run_until(0.5)
    received = []
    sink.on_message(lambda f: received.append(f.payload))
    sender.publish(b"swallowed")
    sched.run_until(2.0)
    assert any(e.kind == "blackhole_drop" for e in log)
    assert received == []  # no path past the black hole


# 14.5 Gray hole
def test_grayhole_drops_some_relays():
    sched, ch, world, log = _ctx(5)
    sender = _make_node(Node, 0, Position(0, 100), sched, ch, world, log, 0)
    gh = _make_node(GrayHoleNode, 1, Position(30, 100), sched, ch, world, log, 1, drop_rate=1.0)
    sink = _make_node(Node, 2, Position(60, 100), sched, ch, world, log, 2)
    for t in (sender.transport, gh.transport, sink.transport):
        t.neighbors()
    sched.run_until(0.5)
    sender.publish(b"maybe")
    sched.run_until(2.0)
    assert any(e.kind == "grayhole_drop" for e in log)


# 14.6 Replay
def test_replay_attacker_replays_captured_frames():
    sched, ch, world, log = _ctx(6)
    sender = _make_node(Node, 0, Position(0, 100), sched, ch, world, log, 0)
    replay = _make_node(ReplayAttackerNode, 1, Position(30, 100), sched, ch, world, log, 1)
    for t in (sender.transport, replay.transport):
        t.neighbors()
    sched.run_until(0.5)
    sender.publish(b"capture me")
    sched.run_until(2.0)
    assert any(e.kind == "replay_capture" for e in log)
    n = replay.replay_all()
    assert n >= 1
    sched.run_until(3.0)
    assert any(e.kind == "replay_burst" for e in log)


# 14.7 Forgery
def test_forgery_emits_bad_signature():
    sched, ch, world, log = _ctx(7)
    target = _make_node(Node, 0, Position(0, 100), sched, ch, world, log, 0)
    forger = _make_node(ForgeryAttackerNode, 1, Position(30, 100), sched, ch, world, log, 1)
    for t in (target.transport, forger.transport):
        t.neighbors()
    sched.run_until(0.5)
    fake_pk = Identity.generate(b"\xab" * 32).public_bytes
    forger.emit_forged(claimed_sender_pk=fake_pk, payload=b"FORGED")
    sched.run_until(2.0)
    # The target's normal verify should reject because the forger signed with
    # its own key, not the claimed_sender_pk's key.
    assert any(e.kind == "drop_bad_signature" for e in log)


# 14.8 Bandwidth flooder
def test_bandwidth_flooder_sends_junk():
    sched, ch, world, log = _ctx(8)
    flooder = _make_node(BandwidthFlooderNode, 1, Position(100, 100), sched, ch, world, log, 1,
                         rate_hz=50.0, junk_size=128)
    other = _make_node(Node, 2, Position(120, 100), sched, ch, world, log, 2)
    for t in (flooder.transport, other.transport):
        t.neighbors()
    sched.run_until(0.5)
    flooder.start(until_s=1.5)  # need a future end-time relative to current sched.now=0.5
    sched.run_until(2.0)
    # Junk arrives; parser rejects, drop events logged
    drops = sum(1 for e in log if e.kind == "drop_parse_error")
    floods = sum(1 for e in log if e.kind == "bandwidth_flood")
    assert floods >= 5
    assert drops >= 1  # the receiver dropped at least one junk frame


# 14.9 Honest-but-curious observer
def test_observer_records_passively():
    sched, ch, world, log = _ctx(9)
    sender = _make_node(Node, 0, Position(0, 100), sched, ch, world, log, 0)
    obs = _make_node(HonestButCuriousNode, 1, Position(30, 100), sched, ch, world, log, 1)
    sink = _make_node(Node, 2, Position(60, 100), sched, ch, world, log, 2)
    for t in (sender.transport, obs.transport, sink.transport):
        t.neighbors()
    sched.run_until(0.5)
    received = []
    sink.on_message(lambda f: received.append(f))
    sender.publish(b"observe me")
    sched.run_until(2.0)
    # observer logged the metadata
    assert len(obs.observed) >= 1
    # but did NOT relay — sink should not receive (observer is the only path)
    assert received == []
