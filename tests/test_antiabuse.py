"""Phase 8 anti-abuse tests."""
from __future__ import annotations

import pytest

from mesh.protocol.antiabuse import (
    AntiAbuseConfig,
    PoWConfig,
    RateLimitConfig,
    RateLimiter,
    Reputation,
    ReputationConfig,
    compute_pow,
    verify_pow,
)
from mesh.node import NodeConfig
from mesh.protocol import GossipConfig
from sim.channel import ChannelConfig
from sim.harness import Lab
from sim.world import Position


# --- rate limiter ----------------------------------------------------------


def test_rate_limiter_allows_under_limit():
    rl = RateLimiter(RateLimitConfig(max_msgs_per_minute=3, window_s=60))
    pk = b"\x01" * 32
    assert rl.allow(pk, 0.0)
    assert rl.allow(pk, 0.1)
    assert rl.allow(pk, 0.2)
    assert not rl.allow(pk, 0.3)


def test_rate_limiter_resets_after_window():
    rl = RateLimiter(RateLimitConfig(max_msgs_per_minute=2, window_s=10))
    pk = b"\x01" * 32
    assert rl.allow(pk, 0.0)
    assert rl.allow(pk, 1.0)
    assert not rl.allow(pk, 2.0)
    assert rl.allow(pk, 12.0)  # outside window


def test_rate_limiter_per_identity():
    rl = RateLimiter(RateLimitConfig(max_msgs_per_minute=1, window_s=60))
    a = b"\x01" * 32
    b = b"\x02" * 32
    assert rl.allow(a, 0.0)
    assert rl.allow(b, 0.0)  # independent
    assert not rl.allow(a, 0.1)


# --- proof of work ---------------------------------------------------------


def test_pow_zero_difficulty_passes():
    assert verify_pow(b"\x00" * 16, b"\x00" * 8, 0) is True


def test_pow_computes_valid_nonce():
    msg_id = b"\x42" * 16
    nonce = compute_pow(msg_id, difficulty_bits=8)
    assert verify_pow(msg_id, nonce, 8)


def test_pow_invalid_nonce_rejected():
    assert verify_pow(b"\x42" * 16, b"\x00" * 8, difficulty_bits=8) is False


# --- reputation ------------------------------------------------------------


def test_reputation_starts_neutral_and_decays_on_bad():
    rep = Reputation(ReputationConfig(bad_signal_threshold=10))
    pk = b"\x01" * 32
    assert rep.is_trusted(pk)
    rep.report_bad(pk)
    rep.report_bad(pk)
    rep.report_bad(pk)
    rep.report_bad(pk)
    rep.report_bad(pk)  # 5 * 10 = -50 from 50 = 0
    assert not rep.is_trusted(pk, threshold=1)


def test_reputation_good_signals_help_recover():
    rep = Reputation(ReputationConfig(bad_signal_threshold=10, decay_per_good=1))
    pk = b"\x01" * 32
    rep.report_bad(pk)
    s1 = rep.score(pk)
    for _ in range(20):
        rep.report_good(pk)
    assert rep.score(pk) > s1


# --- integration: spammer vs honest -----------------------------------------


def test_rate_limit_drops_spammer_at_receiver():
    ctx = Lab.build(
        positions={1: Position(0, 0), 2: Position(20, 0)},
        seed=8,
        channel=ChannelConfig(loss_prob=0.0, discovery_latency_ms=0.0,
                              base_latency_ms=10.0, jitter_latency_ms=0.0,
                              mac_contention_threshold=50, mac_collision_prob=0.0),
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=1.0, suppression_counter=100),
            antiabuse=AntiAbuseConfig(
                rate_limit=RateLimitConfig(max_msgs_per_minute=3, window_s=60),
                pow=PoWConfig(difficulty_bits=0),
                reputation=None,  # disabled to isolate rate limit
            ),
        ),
    )
    ctx.prime_discovery()
    received = []
    ctx.nodes[2].on_message(lambda f: received.append(f.payload))
    # Spammer publishes 10 messages
    for i in range(10):
        ctx.nodes[1].publish(b"spam %d" % i)
        ctx.sched.run_until(0.5 + 0.05 * (i + 1))
    ctx.sched.run_until(5.0)
    drops = sum(1 for e in ctx.log if e.kind == "drop_rate_limited")
    assert len(received) <= 3  # rate limit kicks in
    assert drops >= 6  # remaining were dropped


def test_pow_drops_unsigned_attempt():
    """A frame claiming pow_bits=12 with a zero nonce is dropped."""
    from mesh.crypto import Identity
    from mesh.protocol.message import FLAG_SIGNED, KIND_BROADCAST, Frame
    ctx = Lab.build(
        positions={1: Position(0, 0), 2: Position(20, 0)},
        seed=8,
        channel=ChannelConfig(loss_prob=0.0, discovery_latency_ms=0.0,
                              base_latency_ms=10.0, jitter_latency_ms=0.0),
        node_config=lambda nid: NodeConfig(
            antiabuse=AntiAbuseConfig(
                rate_limit=None, pow=PoWConfig(difficulty_bits=12), reputation=None,
            ),
        ),
    )
    ctx.prime_discovery()
    sender = Identity.generate(b"\xaa" * 32)
    f = Frame(
        kind=KIND_BROADCAST, ttl=8, flags=FLAG_SIGNED, hop_count=0, pow_bits=12,
        sender_pk=sender.public_bytes,
        msg_id=b"\xab" * 16, nonce=b"\x00" * 16, created_ms=0, payload=b"x",
    )
    f = f.with_(signature=sender.sign(f.signing_bytes()))
    ctx.nodes[2]._on_frame(f.to_bytes(), ctx.nodes[2].transport)
    assert any(e.kind == "drop_bad_pow" for e in ctx.log)


def test_signature_verified_on_relay():
    """Per spec §5.5: forged sigs are dropped at any relay, not just at the sink."""
    from mesh.crypto import Identity
    from mesh.protocol.message import FLAG_SIGNED, KIND_BROADCAST, Frame
    ctx = Lab.build(
        positions={1: Position(0, 0), 2: Position(25, 0), 3: Position(50, 0)},
        seed=8, range_m=30.0,
        channel=ChannelConfig(loss_prob=0.0, discovery_latency_ms=0.0,
                              base_latency_ms=10.0, jitter_latency_ms=0.0),
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=1.0, suppression_counter=10),
            antiabuse=AntiAbuseConfig(rate_limit=None, pow=None, reputation=None),
        ),
    )
    ctx.prime_discovery()
    impostor = Identity.generate(b"\xff" * 32)
    f = Frame(
        kind=KIND_BROADCAST, ttl=8, flags=FLAG_SIGNED, hop_count=0, pow_bits=0,
        sender_pk=ctx.nodes[1].identity.public_bytes,
        msg_id=b"\xcc" * 16, nonce=b"\x00" * 16, created_ms=0, payload=b"forged",
    )
    f = f.with_(signature=impostor.sign(f.signing_bytes()))
    # inject directly at relay node 2
    ctx.nodes[2]._on_frame(f.to_bytes(), ctx.nodes[2].transport)
    drops = [e for e in ctx.log if e.kind == "drop_bad_signature"]
    assert any(e.node == 2 for e in drops)
