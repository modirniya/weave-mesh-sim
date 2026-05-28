"""Sealed-box: encrypt-to-public-key using ephemeral X25519 + ChaCha20-Poly1305.

This is the libsodium "sealed_box" pattern (spec §5.1, ADR 001):
  ephemeral_sk, ephemeral_pk = X25519.generate()
  shared = ECDH(ephemeral_sk, recipient_pk)
  key = HKDF(shared || ephemeral_pk || recipient_pk)
  nonce_24 = random
  ct = ChaCha20Poly1305(key, nonce_24[:12]).encrypt(plaintext, ad=ephemeral_pk||recipient_pk)
  wire = ephemeral_pk || nonce_24 || ct

Sender forward-secrecy comes from ephemeral_pk being discarded after send.
"""
from __future__ import annotations

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

EPHEMERAL_PK_LEN = 32
NONCE_LEN = 24  # 24-byte nonce, truncated to 12 for ChaCha20Poly1305
CHACHA_NONCE_LEN = 12
OVERHEAD = EPHEMERAL_PK_LEN + NONCE_LEN + 16  # 16 = Poly1305 tag


def _derive_key(shared: bytes, ephemeral_pk: bytes, recipient_pk: bytes) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"mesh-sealed-box-v1|" + ephemeral_pk + recipient_pk,
    ).derive(shared)


def seal(recipient_public_bytes: bytes, plaintext: bytes) -> bytes:
    if len(recipient_public_bytes) != EPHEMERAL_PK_LEN:
        raise ValueError("recipient public key must be 32 bytes")
    eph_sk = X25519PrivateKey.generate()
    eph_pk_bytes = eph_sk.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    recipient_pk = X25519PublicKey.from_public_bytes(recipient_public_bytes)
    shared = eph_sk.exchange(recipient_pk)
    key = _derive_key(shared, eph_pk_bytes, recipient_public_bytes)
    nonce = os.urandom(NONCE_LEN)
    aad = eph_pk_bytes + recipient_public_bytes
    ct = ChaCha20Poly1305(key).encrypt(nonce[:CHACHA_NONCE_LEN], plaintext, aad)
    return eph_pk_bytes + nonce + ct


def open_sealed(recipient_private_bytes: bytes, sealed: bytes) -> bytes:
    if len(sealed) < OVERHEAD:
        raise ValueError("ciphertext too short")
    eph_pk_bytes = sealed[:EPHEMERAL_PK_LEN]
    nonce = sealed[EPHEMERAL_PK_LEN : EPHEMERAL_PK_LEN + NONCE_LEN]
    ct = sealed[EPHEMERAL_PK_LEN + NONCE_LEN :]
    sk = X25519PrivateKey.from_private_bytes(recipient_private_bytes)
    recipient_pk_bytes = sk.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    eph_pk = X25519PublicKey.from_public_bytes(eph_pk_bytes)
    shared = sk.exchange(eph_pk)
    key = _derive_key(shared, eph_pk_bytes, recipient_pk_bytes)
    aad = eph_pk_bytes + recipient_pk_bytes
    try:
        return ChaCha20Poly1305(key).decrypt(nonce[:CHACHA_NONCE_LEN], ct, aad)
    except InvalidTag as e:
        raise ValueError("decryption failed (invalid tag)") from e


# Keep the private-bytes serialization symmetric with what `session.py` uses
def _sk_to_bytes(sk: X25519PrivateKey) -> bytes:  # pragma: no cover - helper for tests
    return sk.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
