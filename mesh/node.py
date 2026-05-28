"""Mesh node — transport-agnostic (spec §4)."""
from __future__ import annotations

import os
import random
from dataclasses import dataclass, field
from typing import Callable

from mesh.crypto import Identity, SessionKeypair, message_id, verify
from mesh.crypto.identity import PUBKEY_LEN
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
from mesh.protocol.dedup import BloomDedup
from mesh.protocol.gossip import GossipConfig, GossipPolicy
from mesh.protocol.log import EventLog
from mesh.protocol.message import (
    FLAG_SIGNED,
    KIND_ACK,
    KIND_BROADCAST,
    KIND_UNICAST,
    Frame,
    parse,
)
from mesh.protocol.routing.base import UnicastRouter
from mesh.protocol.routing.epidemic import EpidemicRouter
from mesh.protocol.routing.gradient import GradientRouter
from mesh.protocol.storage import MessageStore
from mesh.protocol.unicast import (
    RECIPIENT_PK_LEN,
    build_ack,
    build_unicast,
    is_addressed_to,
    open_unicast,
)
from mesh.transport.base import Transport
from sim.battery import Battery, BatteryConfig


@dataclass
class NodeConfig:
    gossip: GossipConfig = field(default_factory=GossipConfig)
    store_capacity: int = 5000
    ttl_seconds: float = 600.0
    dedup_capacity: int = 50_000
    verify_signatures: bool = True
    router: UnicastRouter | None = None
    ack_timeout_s: float = 5.0
    store_and_forward: bool = True
    antiabuse: AntiAbuseConfig | None = field(default_factory=AntiAbuseConfig)
    battery: BatteryConfig | None = None  # None disables battery accounting
    low_battery_threshold: float = 0.10  # below this, refuse to relay


class Node:
    def __init__(
        self,
        node_id: int,
        identity: Identity,
        transport: Transport,
        config: NodeConfig | None = None,
        rng: random.Random | None = None,
        event_log: EventLog | None = None,
        time_source: Callable[[], float] | None = None,
    ) -> None:
        self.node_id = node_id
        self.identity = identity
        self.session = SessionKeypair.generate()
        self.transport = transport
        self.config = config or NodeConfig()
        self._rng = rng or random.Random()
        self._gossip = GossipPolicy(self.config.gossip, self._rng)
        self._dedup = BloomDedup(capacity=self.config.dedup_capacity)
        self._store = MessageStore(self.config.store_capacity, self.config.ttl_seconds)
        self._heard_counts: dict[bytes, int] = {}
        self._log = event_log
        self._now = time_source or (lambda: 0.0)
        self._app_handlers: list[Callable[[Frame], None]] = []
        self._unicast_handlers: list[Callable[[Frame, bytes], None]] = []
        self._ack_handlers: dict[bytes, Callable[[], None]] = {}
        # discovery directory: identity_pk -> session_pk (learned from observed frames)
        self.session_directory: dict[bytes, bytes] = {}
        # router selection
        self._router = self.config.router or EpidemicRouter()
        # anti-abuse
        aa = self.config.antiabuse or AntiAbuseConfig(rate_limit=None, pow=None, reputation=None)
        self._rate_limiter = RateLimiter(aa.rate_limit) if aa.rate_limit else None
        self._pow = aa.pow
        self._reputation = Reputation(aa.reputation) if aa.reputation else None
        # held messages for store-and-forward (msg_id -> (frame, recipient_pk))
        self._held: dict[bytes, tuple[Frame, bytes]] = {}
        # battery
        self.battery: Battery | None = (
            Battery(self.config.battery) if self.config.battery is not None else None
        )
        transport.on_frame(self._on_frame)

    # --- app API ----------------------------------------------------------

    def on_message(self, handler: Callable[[Frame], None]) -> None:
        """Public broadcast handler — receives every new broadcast."""
        self._app_handlers.append(handler)

    def on_unicast(self, handler: Callable[[Frame, bytes], None]) -> None:
        """Receives (frame, decrypted_payload) for unicasts addressed to us."""
        self._unicast_handlers.append(handler)

    def publish(self, payload: bytes) -> Frame:
        nonce = os.urandom(16)
        mid = message_id(payload, self.identity.public_bytes, nonce)
        pow_bits = self._pow.difficulty_bits if self._pow else 0
        if pow_bits > 0:
            pow_nonce = compute_pow(mid, pow_bits)
            # PoW nonce lives in the last 8 bytes of the wire nonce field
            nonce = nonce[:8] + pow_nonce
            mid = message_id(payload, self.identity.public_bytes, nonce)
        f = Frame(
            kind=KIND_BROADCAST,
            ttl=self.config.gossip.initial_ttl,
            flags=FLAG_SIGNED,
            hop_count=0,
            pow_bits=pow_bits,
            sender_pk=self.identity.public_bytes,
            msg_id=mid,
            nonce=nonce,
            created_ms=int(self._now() * 1000),
            payload=payload,
        )
        signed = f.with_(signature=self.identity.sign(f.signing_bytes()))
        self._dedup.seen(mid)
        self._store.add(signed, int(self._now() * 1000))
        self._heard_counts[mid] = 1
        # advertise our session pubkey in our own directory
        self.session_directory[self.identity.public_bytes] = self.session.public_bytes
        self._emit("publish", mid)
        self.transport.broadcast(signed.to_bytes())
        return signed

    def send_unicast(
        self,
        recipient_identity_pk: bytes,
        recipient_session_pk: bytes,
        payload: bytes,
        on_ack: Callable[[], None] | None = None,
    ) -> Frame:
        """Send an end-to-end encrypted unicast to recipient.

        recipient_session_pk: the recipient's *session* (X25519) public key.
        on_ack: optional callback fired when an ack returns.
        """
        f = build_unicast(
            sender_identity=self.identity,
            recipient_session_pk=recipient_session_pk,
            recipient_identity_pk=recipient_identity_pk,
            payload=payload,
            ttl=self.config.gossip.initial_ttl,
            created_ms=int(self._now() * 1000),
        )
        self._dedup.seen(f.msg_id)
        self._store.add(f, int(self._now() * 1000))
        if on_ack is not None:
            self._ack_handlers[f.msg_id] = on_ack
        self._emit("publish_unicast", f.msg_id)
        # forward via router
        next_hops = self._router.select_next_hops(self, f)
        if not next_hops and self.config.store_and_forward:
            self._held[f.msg_id] = (f, recipient_identity_pk)
            self._emit("hold_unicast", f.msg_id)
        else:
            self.transport.broadcast(f.to_bytes())
        return f

    # --- ingress ---------------------------------------------------------

    def _on_frame(self, raw: bytes, _t: Transport) -> None:
        try:
            f = parse(raw)
        except ValueError as e:
            self._emit("drop_parse_error", None, error=str(e))
            return
        if len(f.sender_pk) != PUBKEY_LEN:
            self._emit("drop_bad_sender_pk", None)
            return
        if self.config.verify_signatures and f.flags & FLAG_SIGNED:
            if self.battery is not None:
                self.battery.verify()
            if not verify(f.sender_pk, f.signing_bytes(), f.signature):
                self._emit("drop_bad_signature", f.msg_id)
                if self._reputation is not None:
                    self._reputation.report_bad(f.sender_pk)
                return
        # PoW check (if frame declares pow_bits, verify it matches)
        if f.pow_bits > 0:
            pow_nonce = f.nonce[8:16]
            if not verify_pow(f.msg_id, pow_nonce, f.pow_bits):
                self._emit("drop_bad_pow", f.msg_id)
                if self._reputation is not None:
                    self._reputation.report_bad(f.sender_pk)
                return
        # Rate limit per sender identity
        if self._rate_limiter is not None:
            if not self._rate_limiter.allow(f.sender_pk, self._now()):
                self._emit("drop_rate_limited", f.msg_id)
                if self._reputation is not None:
                    self._reputation.report_bad(f.sender_pk)
                return
        # Reputation gate
        if self._reputation is not None and not self._reputation.is_trusted(f.sender_pk):
            self._emit("drop_low_reputation", f.msg_id)
            return
        if self._reputation is not None:
            self._reputation.report_good(f.sender_pk)
        # learn directory: identity -> identity (we always know our own session pk
        # for ourselves; for others we will piggy-back via a separate "advert" later)
        # For now record identity->identity (self assertion).
        if f.sender_pk not in self.session_directory:
            self.session_directory[f.sender_pk] = b""  # unknown session pk so far
        # gradient observer hook
        if isinstance(self._router, GradientRouter):
            self._router.observe_with_hops(f.sender_pk, _t.local_id, f.hop_count + 1)
        first_time = not self._dedup.seen(f.msg_id)
        self._heard_counts[f.msg_id] = self._heard_counts.get(f.msg_id, 0) + 1
        if first_time:
            self._store.add(f, int(self._now() * 1000))
            self._emit("receive_new", f.msg_id, frame_kind=f.kind, hop=f.hop_count)
            self._dispatch(f)
            self._maybe_relay(f)
        else:
            self._emit("receive_dup", f.msg_id)
            self._maybe_relay(f)

    def _dispatch(self, f: Frame) -> None:
        if f.kind == KIND_BROADCAST:
            for h in self._app_handlers:
                h(f)
            return
        if f.kind == KIND_UNICAST and is_addressed_to(f, self.identity.public_bytes):
            try:
                pt = open_unicast(self.session.private_bytes, f)
            except ValueError:
                self._emit("drop_undecryptable", f.msg_id)
                return
            self._emit("deliver_unicast", f.msg_id)
            for h in self._unicast_handlers:
                h(f, pt)
            # send an ack back via the same routing
            self._emit_ack(f)
        if f.kind == KIND_ACK and is_addressed_to(f, self.identity.public_bytes):
            try:
                pt = open_unicast(self.session.private_bytes, f)  # same envelope shape
            except ValueError:
                self._emit("drop_undecryptable", f.msg_id)
                return
            orig_mid = pt
            self._emit("receive_ack", f.msg_id, ack_for=orig_mid.hex())
            cb = self._ack_handlers.pop(orig_mid, None)
            if cb is not None:
                cb()

    def _emit_ack(self, original: Frame) -> None:
        # We need the original sender's session pk. If unknown, we cannot ack
        # (the unicast envelope encrypted *to* us did not reveal the sender's
        # session pk). In a real protocol we would advertise session pks via
        # signed beacons. For sim purposes we look it up in our directory.
        sender_session = self.session_directory.get(original.sender_pk)
        if not sender_session:
            self._emit("ack_skipped_no_session_pk", original.msg_id)
            return
        ack = build_ack(
            ack_sender_identity=self.identity,
            recipient_session_pk=sender_session,
            original_recipient_identity_pk=original.sender_pk,
            original_msg_id=original.msg_id,
            ttl=self.config.gossip.initial_ttl,
            created_ms=int(self._now() * 1000),
        )
        self._dedup.seen(ack.msg_id)
        self._store.add(ack, int(self._now() * 1000))
        self._emit("send_ack", ack.msg_id, ack_for=original.msg_id.hex())
        self.transport.broadcast(ack.to_bytes())

    def _maybe_relay(self, f: Frame) -> None:
        # Low-battery nodes refuse to relay (spec §6.1)
        if self.battery is not None and self.battery.level < self.config.low_battery_threshold:
            self._emit("suppress_low_battery", f.msg_id, level=self.battery.level)
            return
        if f.kind == KIND_BROADCAST:
            heard = self._heard_counts.get(f.msg_id, 1)
            if not self._gossip.should_rebroadcast(heard, f.ttl - 1):
                self._emit("suppress", f.msg_id, heard=heard, ttl_left=f.ttl - 1)
                return
            relayed = f.with_(ttl=f.ttl - 1, hop_count=f.hop_count + 1)
            self._emit("relay", relayed.msg_id, hop=relayed.hop_count)
            if self.battery is not None:
                self.battery.send_frame(len(relayed.to_bytes()))
            self.transport.broadcast(relayed.to_bytes())
            return
        # unicast or ack
        if is_addressed_to(f, self.identity.public_bytes):
            return  # we're the recipient — don't relay
        if f.ttl <= 1:
            self._emit("drop_ttl_zero", f.msg_id)
            return
        next_hops = self._router.select_next_hops(self, f)
        if not next_hops:
            if self.config.store_and_forward:
                recipient = f.payload[:RECIPIENT_PK_LEN] if len(f.payload) >= RECIPIENT_PK_LEN else b""
                self._held[f.msg_id] = (f, recipient)
                self._emit("hold_unicast", f.msg_id)
            return
        relayed = f.with_(ttl=f.ttl - 1, hop_count=f.hop_count + 1)
        self._emit("relay_unicast", relayed.msg_id, hop=relayed.hop_count)
        # epidemic just broadcasts; gradient may select a single best next hop
        if len(next_hops) >= len(self.transport.neighbors()):
            self.transport.broadcast(relayed.to_bytes())
        else:
            for nid in next_hops:
                self.transport.send(nid, relayed.to_bytes())

    # --- store-and-forward retry ---------------------------------------

    def retry_held(self) -> int:
        """Attempt to deliver held unicast frames if neighbors are now available."""
        if not self._held:
            return 0
        sent = 0
        for mid, (frame, _recipient) in list(self._held.items()):
            if not self.transport.neighbors():
                continue
            self.transport.broadcast(frame.to_bytes())
            self._emit("retry_held", mid)
            del self._held[mid]
            sent += 1
        return sent

    # --- housekeeping ----------------------------------------------------

    def gc(self) -> None:
        self._store.expire(int(self._now() * 1000))

    def store_size(self) -> int:
        return len(self._store)

    def heard(self, msg_id: bytes) -> int:
        return self._heard_counts.get(msg_id, 0)

    def teach_session(self, identity_pk: bytes, session_pk: bytes) -> None:
        """Out-of-band: prime the session directory (sim convenience)."""
        self.session_directory[identity_pk] = session_pk

    def _emit(self, kind: str, msg_id: bytes | None, **extra) -> None:
        if self._log is not None:
            self._log.record(self._now(), kind, node=self.node_id, msg_id=msg_id, **extra)
