"""Phase 1 crypto tests — property + example tests for identity, session, sealed, msgid."""
from __future__ import annotations

import os

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mesh.crypto import (
    MSGID_LEN,
    Identity,
    SessionKeypair,
    message_id,
    open_sealed,
    seal,
    verify,
)
from mesh.crypto.identity import PRIVKEY_LEN, PUBKEY_LEN, SIGNATURE_LEN
from mesh.crypto.sealed import OVERHEAD


# --- Identity / Ed25519 -----------------------------------------------------


def test_identity_generate_random():
    a = Identity.generate()
    b = Identity.generate()
    assert len(a.public_bytes) == PUBKEY_LEN
    assert len(a.private_bytes) == PRIVKEY_LEN
    assert a.public_bytes != b.public_bytes  # overwhelmingly unlikely to collide


def test_identity_seeded_is_deterministic():
    seed = b"\x01" * PRIVKEY_LEN
    a = Identity.generate(seed=seed)
    b = Identity.generate(seed=seed)
    assert a == b


def test_identity_bad_seed_length():
    with pytest.raises(ValueError):
        Identity.generate(seed=b"\x00" * 10)


def test_sign_verify_roundtrip():
    ident = Identity.generate()
    msg = b"hello mesh"
    sig = ident.sign(msg)
    assert len(sig) == SIGNATURE_LEN
    assert verify(ident.public_bytes, msg, sig)


def test_verify_rejects_tampered_message():
    ident = Identity.generate()
    sig = ident.sign(b"a")
    assert not verify(ident.public_bytes, b"b", sig)


def test_verify_rejects_wrong_key():
    a = Identity.generate()
    other = Identity.generate()
    sig = a.sign(b"x")
    assert not verify(other.public_bytes, b"x", sig)


def test_verify_rejects_malformed_inputs():
    ident = Identity.generate()
    sig = ident.sign(b"x")
    assert not verify(b"\x00" * 10, b"x", sig)
    assert not verify(ident.public_bytes, b"x", b"\x00" * 10)


@settings(max_examples=200, deadline=None)
@given(payload=st.binary(min_size=0, max_size=512))
def test_property_any_payload_roundtrips(payload):
    ident = Identity.generate(seed=b"\x07" * PRIVKEY_LEN)
    sig = ident.sign(payload)
    assert verify(ident.public_bytes, payload, sig)


@settings(max_examples=100, deadline=None)
@given(payload=st.binary(min_size=1, max_size=128), bit=st.integers(min_value=0, max_value=7))
def test_property_single_bit_flip_fails(payload, bit):
    ident = Identity.generate(seed=b"\x11" * PRIVKEY_LEN)
    sig = ident.sign(payload)
    flipped = bytes([payload[0] ^ (1 << bit)]) + payload[1:]
    if flipped == payload:
        return
    assert not verify(ident.public_bytes, flipped, sig)


# --- Session / X25519 -------------------------------------------------------


def test_session_shared_secret_symmetric():
    a = SessionKeypair.generate()
    b = SessionKeypair.generate()
    s_ab = a.shared_secret(b.public_bytes)
    s_ba = b.shared_secret(a.public_bytes)
    assert s_ab == s_ba
    assert len(s_ab) == 32


def test_session_secrets_differ_across_sessions():
    a = SessionKeypair.generate()
    b1 = SessionKeypair.generate()
    b2 = SessionKeypair.generate()
    assert a.shared_secret(b1.public_bytes) != a.shared_secret(b2.public_bytes)


def test_session_rejects_malformed_peer_key():
    a = SessionKeypair.generate()
    with pytest.raises(ValueError):
        a.shared_secret(b"\x00" * 5)


# --- Sealed box -------------------------------------------------------------


def test_sealed_box_roundtrip():
    recipient = SessionKeypair.generate()
    pt = b"private hello"
    sealed = seal(recipient.public_bytes, pt)
    assert len(sealed) >= len(pt) + OVERHEAD
    assert open_sealed(recipient.private_bytes, sealed) == pt


def test_sealed_box_wrong_recipient_fails():
    a = SessionKeypair.generate()
    b = SessionKeypair.generate()
    sealed = seal(a.public_bytes, b"secret")
    with pytest.raises(ValueError):
        open_sealed(b.private_bytes, sealed)


def test_sealed_box_tampered_ciphertext_fails():
    a = SessionKeypair.generate()
    sealed = bytearray(seal(a.public_bytes, b"secret"))
    sealed[-1] ^= 0x01
    with pytest.raises(ValueError):
        open_sealed(a.private_bytes, bytes(sealed))


def test_sealed_box_truncated_fails():
    a = SessionKeypair.generate()
    sealed = seal(a.public_bytes, b"x")
    with pytest.raises(ValueError):
        open_sealed(a.private_bytes, sealed[:10])


def test_sealed_box_nonce_makes_each_ct_distinct():
    a = SessionKeypair.generate()
    pt = b"identical"
    c1 = seal(a.public_bytes, pt)
    c2 = seal(a.public_bytes, pt)
    assert c1 != c2  # ephemeral keys + nonces differ


@settings(max_examples=100, deadline=None)
@given(plaintext=st.binary(min_size=0, max_size=256))
def test_property_sealed_roundtrip(plaintext):
    a = SessionKeypair.generate()
    sealed = seal(a.public_bytes, plaintext)
    assert open_sealed(a.private_bytes, sealed) == plaintext


# --- Message ID -------------------------------------------------------------


def test_msgid_length_and_determinism():
    mid = message_id(b"payload", b"\x00" * 32, b"\x01" * 16)
    assert len(mid) == MSGID_LEN
    assert mid == message_id(b"payload", b"\x00" * 32, b"\x01" * 16)


def test_msgid_changes_on_any_input_change():
    base = message_id(b"p", b"\x00" * 32, b"\x01" * 16)
    assert base != message_id(b"p!", b"\x00" * 32, b"\x01" * 16)
    assert base != message_id(b"p", b"\x01" + b"\x00" * 31, b"\x01" * 16)
    assert base != message_id(b"p", b"\x00" * 32, b"\x02" * 16)


@settings(max_examples=200, deadline=None)
@given(p1=st.binary(max_size=64), p2=st.binary(max_size=64))
def test_property_msgid_uniqueness_under_distinct_payload(p1, p2):
    sender = b"\x00" * 32
    nonce = b"\x00" * 16
    if p1 == p2:
        assert message_id(p1, sender, nonce) == message_id(p2, sender, nonce)
    else:
        assert message_id(p1, sender, nonce) != message_id(p2, sender, nonce)


def test_msgid_random_collision_sanity():
    # Quick sanity check — generate 10k random IDs, none should collide
    seen = set()
    for _ in range(10_000):
        mid = message_id(os.urandom(32), os.urandom(32), os.urandom(16))
        assert mid not in seen
        seen.add(mid)
