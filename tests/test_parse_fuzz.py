"""Hypothesis fuzz of Frame.parse (Path A Phase 3).

Contract: parse(buf) must either return a valid Frame or raise ValueError.
Never any other exception type, never silently corrupt state, never crash.

Memory safety: payload_len is hard-capped at MAX_PAYLOAD_LEN to prevent
an attacker from triggering a multi-gigabyte allocation by claiming a
huge payload.
"""
from __future__ import annotations

import struct
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from mesh.protocol.message import (
    MAGIC,
    MAX_PAYLOAD_LEN,
    SIGNATURE_LEN,
    VERSION,
    _HDR_PRE_SIG_LEN,
    parse,
)

CORPUS_DIR = Path(__file__).parent / "fuzz_corpus"


# --- pure-random fuzz -------------------------------------------------------


@settings(max_examples=2000, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(buf=st.binary(min_size=0, max_size=8192))
def test_property_parse_never_crashes_on_random_input(buf: bytes):
    try:
        parse(buf)
    except ValueError:
        pass  # the contract


@settings(max_examples=200, deadline=None)
@given(buf=st.binary(min_size=0, max_size=20))
def test_property_short_inputs_raise_value_error(buf: bytes):
    if len(buf) >= _HDR_PRE_SIG_LEN + SIGNATURE_LEN:
        return
    with pytest.raises(ValueError):
        parse(buf)


# --- targeted truncation -----------------------------------------------------


def _valid_frame_bytes() -> bytes:
    """Construct a minimal valid frame for truncation tests."""
    head = struct.pack(
        ">HBBBBBB32s16s16sQI",
        MAGIC, VERSION, 0, 8, 2, 0, 0,
        b"\x00" * 32, b"\xaa" * 16, b"\x01" * 16, 0, 4,
    )
    sig = b"\x00" * SIGNATURE_LEN
    payload = b"AAAA"
    return head + sig + payload


def test_truncation_at_every_byte_boundary():
    """For every prefix of a valid frame, parse() returns or raises ValueError."""
    full = _valid_frame_bytes()
    for n in range(len(full)):
        prefix = full[:n]
        try:
            parse(prefix)
        except ValueError:
            pass  # contract holds


def test_invalid_magic_rejected():
    full = bytearray(_valid_frame_bytes())
    full[0] = 0xDE
    with pytest.raises(ValueError, match="bad magic"):
        parse(bytes(full))


def test_invalid_version_rejected():
    full = bytearray(_valid_frame_bytes())
    full[2] = 99
    with pytest.raises(ValueError, match="unsupported version"):
        parse(bytes(full))


def test_payload_len_overflow_rejected_fast():
    """Claim payload_len = 2^31 — must reject without trying to allocate it."""
    head = struct.pack(
        ">HBBBBBB32s16s16sQI",
        MAGIC, VERSION, 0, 8, 0, 0, 0,
        b"\x00" * 32, b"\xaa" * 16, b"\x01" * 16, 0,
        2_147_483_647,  # way over MAX_PAYLOAD_LEN
    )
    buf = head + b"\x00" * SIGNATURE_LEN + b"AAAA"
    with pytest.raises(ValueError, match="exceeds MAX_PAYLOAD_LEN"):
        parse(buf)


def test_payload_len_just_above_max_rejected():
    head = struct.pack(
        ">HBBBBBB32s16s16sQI",
        MAGIC, VERSION, 0, 8, 0, 0, 0,
        b"\x00" * 32, b"\xaa" * 16, b"\x01" * 16, 0,
        MAX_PAYLOAD_LEN + 1,
    )
    buf = head + b"\x00" * SIGNATURE_LEN
    with pytest.raises(ValueError, match="exceeds MAX_PAYLOAD_LEN"):
        parse(buf)


def test_payload_len_claimed_larger_than_buffer():
    """payload_len claims 1000 but only 4 bytes follow signature."""
    head = struct.pack(
        ">HBBBBBB32s16s16sQI",
        MAGIC, VERSION, 0, 8, 0, 0, 0,
        b"\x00" * 32, b"\xaa" * 16, b"\x01" * 16, 0, 1000,
    )
    buf = head + b"\x00" * SIGNATURE_LEN + b"AAAA"
    with pytest.raises(ValueError, match="truncated payload"):
        parse(buf)


def test_input_type_validation():
    with pytest.raises(ValueError):
        parse("not bytes")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        parse(None)  # type: ignore[arg-type]


# --- regression corpus ------------------------------------------------------
# Any input historically found by Hypothesis to cause a non-ValueError
# exception lands here as a permanent regression test.


@pytest.mark.parametrize("path", sorted(CORPUS_DIR.glob("*.bin")))
def test_regression_corpus_input(path: Path):
    buf = path.read_bytes()
    try:
        parse(buf)
    except ValueError:
        pass
