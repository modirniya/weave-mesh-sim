"""Unicast envelope built on top of the wire Frame (spec §5.4).

The Frame.payload for a unicast message has structure:
  recipient_pk     32B  (Ed25519 identity of intended recipient)
  ciphertext       N B  (sealed-box for recipient.session.public_bytes)

Recipient_pk is in the clear so intermediaries can route; sender identity
is in Frame.sender_pk. The sealed ciphertext binds the actual payload.

For acks: KIND_ACK frames carry payload = recipient_pk(32) + sealed_ack_ct
where the sealed_ack_ct decrypts to the original msg_id (16 bytes).
"""
from __future__ import annotations

import os

from mesh.crypto import message_id, open_sealed, seal
from mesh.crypto.identity import Identity
from mesh.protocol.message import (
    FLAG_ENCRYPTED,
    FLAG_SIGNED,
    KIND_ACK,
    KIND_UNICAST,
    Frame,
)

RECIPIENT_PK_LEN = 32  # Ed25519 identity pubkey


def build_unicast(
    sender_identity: Identity,
    recipient_session_pk: bytes,
    recipient_identity_pk: bytes,
    payload: bytes,
    ttl: int,
    created_ms: int,
) -> Frame:
    """Encrypt + sign a unicast frame addressed to recipient."""
    ct = seal(recipient_session_pk, payload)
    envelope = recipient_identity_pk + ct
    nonce = os.urandom(16)
    mid = message_id(envelope, sender_identity.public_bytes, nonce)
    f = Frame(
        kind=KIND_UNICAST,
        ttl=ttl,
        flags=FLAG_SIGNED | FLAG_ENCRYPTED,
        hop_count=0,
        pow_bits=0,
        sender_pk=sender_identity.public_bytes,
        msg_id=mid,
        nonce=nonce,
        created_ms=created_ms,
        payload=envelope,
    )
    return f.with_(signature=sender_identity.sign(f.signing_bytes()))


def open_unicast(
    recipient_session_private: bytes,
    frame: Frame,
) -> bytes:
    """Return decrypted plaintext. Raises ValueError if not addressable."""
    if frame.kind not in (KIND_UNICAST, KIND_ACK):
        raise ValueError("not a unicast/ack frame")
    if len(frame.payload) < RECIPIENT_PK_LEN:
        raise ValueError("truncated envelope")
    ct = frame.payload[RECIPIENT_PK_LEN:]
    return open_sealed(recipient_session_private, ct)


def is_addressed_to(frame: Frame, my_identity_pk: bytes) -> bool:
    if frame.kind not in (KIND_UNICAST, KIND_ACK):
        return False
    if len(frame.payload) < RECIPIENT_PK_LEN:
        return False
    return frame.payload[:RECIPIENT_PK_LEN] == my_identity_pk


def build_ack(
    ack_sender_identity: Identity,
    recipient_session_pk: bytes,
    original_recipient_identity_pk: bytes,
    original_msg_id: bytes,
    ttl: int,
    created_ms: int,
) -> Frame:
    """An ack is a sealed message back to the original sender, payload = original_msg_id."""
    ct = seal(recipient_session_pk, original_msg_id)
    envelope = original_recipient_identity_pk + ct
    nonce = os.urandom(16)
    mid = message_id(envelope, ack_sender_identity.public_bytes, nonce)
    f = Frame(
        kind=KIND_ACK,
        ttl=ttl,
        flags=FLAG_SIGNED | FLAG_ENCRYPTED,
        hop_count=0,
        pow_bits=0,
        sender_pk=ack_sender_identity.public_bytes,
        msg_id=mid,
        nonce=nonce,
        created_ms=created_ms,
        payload=envelope,
    )
    return f.with_(signature=ack_sender_identity.sign(f.signing_bytes()))
