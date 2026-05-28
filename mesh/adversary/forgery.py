"""Forgery attacker: sends messages with invalid signatures."""
from __future__ import annotations

import os

from mesh.crypto import Identity
from mesh.crypto.msgid import message_id
from mesh.node import Node
from mesh.protocol.message import FLAG_SIGNED, KIND_BROADCAST, Frame


class ForgeryAttackerNode(Node):
    def emit_forged(self, claimed_sender_pk: bytes, payload: bytes) -> Frame:
        """Send a frame signed by ourselves but claiming claimed_sender_pk."""
        nonce = os.urandom(16)
        mid = message_id(payload, claimed_sender_pk, nonce)
        f = Frame(
            kind=KIND_BROADCAST,
            ttl=self.config.gossip.initial_ttl,
            flags=FLAG_SIGNED,
            hop_count=0,
            pow_bits=0,
            sender_pk=claimed_sender_pk,
            msg_id=mid,
            nonce=nonce,
            created_ms=int(self._now() * 1000),
            payload=payload,
        )
        # Sign with OUR identity — this will fail verify(claimed_sender_pk, ...)
        forged = f.with_(signature=self.identity.sign(f.signing_bytes()))
        self._emit("forgery_emit", mid)
        self.transport.broadcast(forged.to_bytes())
        return forged
