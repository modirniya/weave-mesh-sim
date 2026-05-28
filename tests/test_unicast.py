"""Phase 7 unicast tests: epidemic + gradient + acks + store-and-forward."""
from __future__ import annotations

import random

import pytest

from mesh.crypto import Identity
from mesh.node import Node, NodeConfig
from mesh.protocol import EventLog, GossipConfig
from mesh.protocol.routing import EpidemicRouter, GradientRouter
from mesh.transport import SimulatedTransport
from sim.channel import Channel, ChannelConfig
from sim.harness import Lab
from sim.scheduler import Scheduler
from sim.world import Position, World


@pytest.fixture(autouse=True)
def _reset_registry():
    SimulatedTransport.reset_registry()
    yield
    SimulatedTransport.reset_registry()


def _build_chain(n: int, range_m: float = 30.0, seed: int = 0, router_factory=None) -> tuple:
    return Lab.build(
        positions={i: Position(i * 25.0, 50.0) for i in range(n)},
        seed=seed,
        world_w=n * 30.0,
        world_h=100.0,
        range_m=range_m,
        channel=ChannelConfig(loss_prob=0.0, discovery_latency_ms=0.0,
                              base_latency_ms=10.0, jitter_latency_ms=0.0,
                              mac_contention_threshold=50, mac_collision_prob=0.0),
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=1.0, suppression_counter=n + 4, initial_ttl=n + 4),
            router=router_factory() if router_factory else EpidemicRouter(),
        ),
    )


def _prime_sessions(ctx) -> None:
    """All nodes know everyone's identity_pk -> session_pk (out-of-band)."""
    for n in ctx.nodes.values():
        for other in ctx.nodes.values():
            n.teach_session(other.identity.public_bytes, other.session.public_bytes)


# --- epidemic ---------------------------------------------------------------


def test_epidemic_delivers_to_recipient():
    ctx = _build_chain(5)
    _prime_sessions(ctx)
    ctx.prime_discovery()
    received: list[bytes] = []
    ctx.nodes[4].on_unicast(lambda f, pt: received.append(pt))
    ctx.nodes[0].send_unicast(
        ctx.nodes[4].identity.public_bytes,
        ctx.nodes[4].session.public_bytes,
        b"hello recipient",
    )
    ctx.sched.run_until(5.0)
    assert received == [b"hello recipient"]


def test_epidemic_non_recipient_cannot_decrypt():
    ctx = _build_chain(5)
    _prime_sessions(ctx)
    ctx.prime_discovery()
    interceptor_received: list[bytes] = []
    ctx.nodes[2].on_unicast(lambda f, pt: interceptor_received.append(pt))
    ctx.nodes[4].on_unicast(lambda f, pt: None)
    ctx.nodes[0].send_unicast(
        ctx.nodes[4].identity.public_bytes,
        ctx.nodes[4].session.public_bytes,
        b"only for 4",
    )
    ctx.sched.run_until(5.0)
    # node 2 sees the frame in transit but is not addressed to it
    assert interceptor_received == []


# --- gradient ---------------------------------------------------------------


def test_gradient_uses_observed_distance():
    ctx = _build_chain(5, router_factory=GradientRouter)
    _prime_sessions(ctx)
    ctx.prime_discovery()
    # First, give the network observation traffic: node 4 broadcasts so
    # everyone learns where it is.
    ctx.nodes[4].publish(b"i am node 4")
    ctx.sched.run_until(2.0)
    received: list[bytes] = []
    ctx.nodes[4].on_unicast(lambda f, pt: received.append(pt))
    ctx.nodes[0].send_unicast(
        ctx.nodes[4].identity.public_bytes,
        ctx.nodes[4].session.public_bytes,
        b"hello via gradient",
    )
    ctx.sched.run_until(5.0)
    assert received == [b"hello via gradient"]


def test_gradient_falls_back_to_flood_when_no_observations():
    """With fallback_to_flood=True, gradient still delivers even with no priors."""
    ctx = _build_chain(5, router_factory=GradientRouter)
    _prime_sessions(ctx)
    ctx.prime_discovery()
    received: list[bytes] = []
    ctx.nodes[4].on_unicast(lambda f, pt: received.append(pt))
    ctx.nodes[0].send_unicast(
        ctx.nodes[4].identity.public_bytes,
        ctx.nodes[4].session.public_bytes,
        b"cold start",
    )
    ctx.sched.run_until(5.0)
    assert received == [b"cold start"]


# --- acks -------------------------------------------------------------------


def test_ack_returns_to_sender():
    ctx = _build_chain(3)
    _prime_sessions(ctx)
    ctx.prime_discovery()
    received: list[bytes] = []
    ack_fired = []
    ctx.nodes[2].on_unicast(lambda f, pt: received.append(pt))
    ctx.nodes[0].send_unicast(
        ctx.nodes[2].identity.public_bytes,
        ctx.nodes[2].session.public_bytes,
        b"please ack",
        on_ack=lambda: ack_fired.append(True),
    )
    ctx.sched.run_until(5.0)
    assert received == [b"please ack"]
    assert ack_fired == [True]


def test_ack_cannot_be_forged_by_intermediate():
    """Intermediate node doesn't have sender's session_sk so cannot create a
    decryptable ack addressed to sender's identity_pk that the sender will
    accept as referring to a particular msg_id."""
    ctx = _build_chain(3)
    _prime_sessions(ctx)
    ctx.prime_discovery()
    # Disable real delivery: intermediate (node 1) will try to forge an ack.
    # Send unicast from 0 to 2; before 2 acks, node 1 also "acks" with a different
    # msg_id. Node 0's ack handler should only fire for the legitimate ack.
    ack_count = [0]
    ctx.nodes[2].on_unicast(lambda f, pt: None)

    def _bump():
        ack_count[0] += 1

    sent = ctx.nodes[0].send_unicast(
        ctx.nodes[2].identity.public_bytes,
        ctx.nodes[2].session.public_bytes,
        b"hi",
        on_ack=_bump,
    )
    # Have node 1 send a fake "ack" claiming a random msg_id.
    from mesh.protocol.unicast import build_ack
    fake = build_ack(
        ack_sender_identity=ctx.nodes[1].identity,
        recipient_session_pk=ctx.nodes[0].session.public_bytes,
        original_recipient_identity_pk=ctx.nodes[0].identity.public_bytes,
        original_msg_id=b"\xde" * 16,  # not the real msg_id
        ttl=8,
        created_ms=0,
    )
    ctx.transports[1].broadcast(fake.to_bytes())
    ctx.sched.run_until(5.0)
    # The real ack fires the callback exactly once; fake doesn't match sent.msg_id
    assert ack_count[0] == 1


# --- store-and-forward -----------------------------------------------------


def test_store_and_forward_holds_when_no_peers():
    sched = Scheduler()
    rng = random.Random(0)
    ch = Channel(ChannelConfig(loss_prob=0.0, discovery_latency_ms=0.0), rng)
    world = World(500, 200, range_m=30.0)
    world.add_node(1, Position(0, 0))
    t1 = SimulatedTransport(1, world, ch, sched)
    log = EventLog()
    n1 = Node(1, Identity.generate(b"\x01" * 32), t1, event_log=log,
              time_source=lambda: sched.now)
    recipient_identity = Identity.generate(b"\x02" * 32)
    n1.teach_session(recipient_identity.public_bytes, b"\x33" * 32)
    # No neighbors at all
    n1.send_unicast(recipient_identity.public_bytes, b"\x33" * 32, b"queued")
    sched.run_until(1.0)
    # The send is held
    assert any(e.kind == "hold_unicast" for e in log)


def test_store_and_forward_drains_on_reconnect():
    sched = Scheduler()
    rng = random.Random(0)
    ch = Channel(ChannelConfig(loss_prob=0.0, discovery_latency_ms=0.0), rng)
    world = World(500, 200, range_m=30.0)
    world.add_node(1, Position(0, 0))
    t1 = SimulatedTransport(1, world, ch, sched)
    log = EventLog()
    n1 = Node(1, Identity.generate(b"\x01" * 32), t1, event_log=log,
              time_source=lambda: sched.now)
    # Phantom recipient address (no real node yet). Hold.
    fake_pk = b"\x42" * 32
    n1.teach_session(fake_pk, b"\x77" * 32)
    n1.send_unicast(fake_pk, b"\x77" * 32, b"q")
    sched.run_until(1.0)
    # Now another node appears in range and a retry happens.
    world.add_node(2, Position(20, 0))
    t2 = SimulatedTransport(2, world, ch, sched)
    Node(2, Identity.generate(b"\x02" * 32), t2, event_log=log,
         time_source=lambda: sched.now)
    t1.neighbors(); t2.neighbors()
    sched.run_until(1.5)
    n1.retry_held()
    sched.run_until(3.0)
    assert any(e.kind == "retry_held" for e in log)


# --- strategy parity test --------------------------------------------------


def test_strategy_parity_both_deliver():
    """Both strategies deliver the same payload in the same chain."""
    for factory in (EpidemicRouter, GradientRouter):
        SimulatedTransport.reset_registry()
        ctx = _build_chain(5, router_factory=factory)
        _prime_sessions(ctx)
        ctx.prime_discovery()
        # warm up gradient
        if factory is GradientRouter:
            ctx.nodes[4].publish(b"announce")
            ctx.sched.run_until(2.0)
        received: list[bytes] = []
        ctx.nodes[4].on_unicast(lambda f, pt: received.append(pt))
        ctx.nodes[0].send_unicast(
            ctx.nodes[4].identity.public_bytes,
            ctx.nodes[4].session.public_bytes,
            b"parity check",
        )
        ctx.sched.run_until(5.0)
        assert received == [b"parity check"], f"failed with {factory.__name__}"
