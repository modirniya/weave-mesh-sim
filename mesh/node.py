"""Mesh node — transport-agnostic (spec §4).

A Node ties together: identity, session keys, transport, message store,
gossip policy, structured logger. It receives raw frames from its transport
and produces frames the transport sends.
"""
from __future__ import annotations

import os
import random
from dataclasses import dataclass, field
from typing import Callable

from mesh.crypto import Identity, SessionKeypair, message_id, verify
from mesh.crypto.identity import PUBKEY_LEN
from mesh.protocol.dedup import BloomDedup
from mesh.protocol.gossip import GossipConfig, GossipPolicy
from mesh.protocol.log import EventLog
from mesh.protocol.message import (
    FLAG_SIGNED,
    KIND_BROADCAST,
    Frame,
    parse,
)
from mesh.protocol.storage import MessageStore
from mesh.transport.base import Transport


@dataclass
class NodeConfig:
    gossip: GossipConfig = field(default_factory=GossipConfig)
    store_capacity: int = 5000
    ttl_seconds: float = 600.0
    dedup_capacity: int = 50_000
    verify_signatures: bool = True  # spec §5.5 — verify on every relay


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
        # public-key -> last-known node id (for routing — populated by Phase 7)
        self.peer_directory: dict[bytes, int] = {}
        transport.on_frame(self._on_frame)

    # --- app API ----------------------------------------------------------

    def on_message(self, handler: Callable[[Frame], None]) -> None:
        """Register a callback invoked when a new broadcast/unicast arrives for us."""
        self._app_handlers.append(handler)

    def publish(self, payload: bytes) -> Frame:
        """Send a public broadcast (spec §5.3)."""
        nonce = os.urandom(16)
        mid = message_id(payload, self.identity.public_bytes, nonce)
        f = Frame(
            kind=KIND_BROADCAST,
            ttl=self.config.gossip.initial_ttl,
            flags=FLAG_SIGNED,
            hop_count=0,
            pow_bits=0,
            sender_pk=self.identity.public_bytes,
            msg_id=mid,
            nonce=nonce,
            created_ms=int(self._now() * 1000),
            payload=payload,
        )
        signed = f.with_(signature=self.identity.sign(f.signing_bytes()))
        # Record locally so we don't echo it back via dedup miss.
        self._dedup.seen(mid)
        self._store.add(signed, int(self._now() * 1000))
        self._heard_counts[mid] = 1
        self._emit("publish", mid)
        self.transport.broadcast(signed.to_bytes())
        return signed

    # --- frame ingress ---------------------------------------------------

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
            if not verify(f.sender_pk, f.signing_bytes(), f.signature):
                self._emit("drop_bad_signature", f.msg_id)
                return
        # learn directory entry (no impersonation: only self-asserted)
        self.peer_directory.setdefault(f.sender_pk, -1)
        # dedup + counter
        first_time = not self._dedup.seen(f.msg_id)
        self._heard_counts[f.msg_id] = self._heard_counts.get(f.msg_id, 0) + 1
        if first_time:
            self._store.add(f, int(self._now() * 1000))
            self._emit("receive_new", f.msg_id, frame_kind=f.kind, hop=f.hop_count)
            self._deliver_locally(f)
            self._maybe_relay(f)
        else:
            self._emit("receive_dup", f.msg_id)
            # still consider relaying if counter hasn't tripped (gossip suppression
            # depends on cumulative count)
            self._maybe_relay(f)

    def _maybe_relay(self, f: Frame) -> None:
        if f.kind != KIND_BROADCAST:
            return  # unicast routing handled by Phase 7
        heard = self._heard_counts.get(f.msg_id, 1)
        if not self._gossip.should_rebroadcast(heard, f.ttl - 1):
            self._emit("suppress", f.msg_id, heard=heard, ttl_left=f.ttl - 1)
            return
        relayed = f.with_(ttl=f.ttl - 1, hop_count=f.hop_count + 1)
        # re-sign on relay? spec says verify on every relay — we keep the original
        # signature (it covers payload + content-addressed fields), and resign only
        # if the relayer mutates anything the signature covers. The ttl/hop_count
        # are NOT covered by the signature in our format, so original sig stands.
        self._emit("relay", relayed.msg_id, hop=relayed.hop_count)
        self.transport.broadcast(relayed.to_bytes())

    def _deliver_locally(self, f: Frame) -> None:
        for h in self._app_handlers:
            h(f)

    # --- housekeeping ----------------------------------------------------

    def gc(self) -> None:
        self._store.expire(int(self._now() * 1000))

    def store_size(self) -> int:
        return len(self._store)

    def heard(self, msg_id: bytes) -> int:
        return self._heard_counts.get(msg_id, 0)

    # --- internals -------------------------------------------------------

    def _emit(self, kind: str, msg_id: bytes | None, **extra) -> None:
        if self._log is not None:
            self._log.record(self._now(), kind, node=self.node_id, msg_id=msg_id, **extra)
