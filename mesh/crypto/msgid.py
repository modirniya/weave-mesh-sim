"""Content-addressed message IDs (spec §5.1).

id = SHA-256(payload || sender_pubkey || nonce) truncated to 16 bytes.
Truncation is fine: 128-bit collision space is plenty for a mesh.
"""
from __future__ import annotations

import hashlib

MSGID_LEN = 16


def message_id(payload: bytes, sender_pubkey: bytes, nonce: bytes) -> bytes:
    h = hashlib.sha256()
    h.update(payload)
    h.update(sender_pubkey)
    h.update(nonce)
    return h.digest()[:MSGID_LEN]
