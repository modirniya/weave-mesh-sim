"""Wire format for mesh messages.

A frame is a length-prefixed CBOR-ish dict, but here we use a hand-rolled
struct (fixed header + variable payload) to avoid the cbor2 dependency and
keep the format inspectable. Every field is explicit.

Header layout (binary):
  magic        u16  (0xBEEF)
  version      u8   (0x01)
  kind         u8   (0=broadcast, 1=unicast, 2=ack)
  ttl          u8   (decrements each hop)
  flags        u8   (bit0=encrypted, bit1=signed)
  hop_count    u8   (increments each hop)
  pow_bits     u8   (proof-of-work difficulty included in id)
  sender_pk    32B  (Ed25519 public key)
  msg_id       16B  (content-addressed id)
  nonce        16B
  created_ms   u64  (sender wall-clock; for expiry)
  payload_len  u32
  signature    64B  (Ed25519 over header[0:..signature] || payload)
  payload      variable
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

from mesh.crypto.identity import PUBKEY_LEN, SIGNATURE_LEN
from mesh.crypto.msgid import MSGID_LEN

MAGIC = 0xBEEF
VERSION = 1

KIND_BROADCAST = 0
KIND_UNICAST = 1
KIND_ACK = 2

FLAG_ENCRYPTED = 0x01
FLAG_SIGNED = 0x02

# Layout WITHOUT signature
_HDR_PRE_SIG = struct.Struct(">HBBBBBB32s16s16sQI")  # magic..payload_len  (no signature yet)
_HDR_PRE_SIG_LEN = _HDR_PRE_SIG.size  # bytes before signature


@dataclass(frozen=True)
class Frame:
    kind: int
    ttl: int
    flags: int
    hop_count: int
    pow_bits: int
    sender_pk: bytes
    msg_id: bytes
    nonce: bytes
    created_ms: int
    payload: bytes
    signature: bytes = b""

    def to_bytes(self) -> bytes:
        if len(self.sender_pk) != PUBKEY_LEN:
            raise ValueError("sender_pk wrong length")
        if len(self.msg_id) != MSGID_LEN:
            raise ValueError("msg_id wrong length")
        if len(self.nonce) != 16:
            raise ValueError("nonce wrong length")
        if len(self.signature) not in (0, SIGNATURE_LEN):
            raise ValueError("signature wrong length")
        head = _HDR_PRE_SIG.pack(
            MAGIC,
            VERSION,
            self.kind,
            self.ttl,
            self.flags,
            self.hop_count,
            self.pow_bits,
            self.sender_pk,
            self.msg_id,
            self.nonce,
            self.created_ms,
            len(self.payload),
        )
        sig = self.signature if self.signature else b"\x00" * SIGNATURE_LEN
        return head + sig + self.payload

    def signing_bytes(self) -> bytes:
        """Bytes covered by the signature.

        Excludes the per-hop mutable fields (ttl, hop_count) so that relays
        do not invalidate the signature when they decrement TTL.
        """
        import struct as _s
        head = _s.pack(
            ">HBBBB32s16s16sQI",
            MAGIC,
            VERSION,
            self.kind,
            self.flags,
            self.pow_bits,
            self.sender_pk,
            self.msg_id,
            self.nonce,
            self.created_ms,
            len(self.payload),
        )
        return head + self.payload

    def with_(self, **kwargs) -> Frame:
        d = self.__dict__.copy()
        d.update(kwargs)
        return Frame(**d)


# Hard upper bound on payload size — defends against attacker-controlled
# `payload_len` claiming gigabytes. 16 MB is comfortably larger than any
# legitimate use (scenario 29 is 1 MB) and small enough that an attacker
# can't OOM us by claiming it.
MAX_PAYLOAD_LEN = 16 * 1024 * 1024


def parse(buf: bytes) -> Frame:
    if not isinstance(buf, (bytes, bytearray, memoryview)):
        raise ValueError("input must be bytes-like")
    if len(buf) < _HDR_PRE_SIG_LEN + SIGNATURE_LEN:
        raise ValueError("frame too short")
    try:
        (
            magic,
            version,
            kind,
            ttl,
            flags,
            hop_count,
            pow_bits,
            sender_pk,
            msg_id,
            nonce,
            created_ms,
            payload_len,
        ) = _HDR_PRE_SIG.unpack_from(buf, 0)
    except Exception as e:  # struct.error etc — bytes too short for the slice
        raise ValueError(f"struct unpack failed: {e}") from e
    if magic != MAGIC:
        raise ValueError("bad magic")
    if version != VERSION:
        raise ValueError(f"unsupported version {version}")
    if payload_len > MAX_PAYLOAD_LEN:
        raise ValueError(f"payload_len {payload_len} exceeds MAX_PAYLOAD_LEN")
    sig_off = _HDR_PRE_SIG_LEN
    signature = buf[sig_off : sig_off + SIGNATURE_LEN]
    payload = buf[sig_off + SIGNATURE_LEN : sig_off + SIGNATURE_LEN + payload_len]
    if len(payload) != payload_len:
        raise ValueError("truncated payload")
    return Frame(
        kind=kind,
        ttl=ttl,
        flags=flags,
        hop_count=hop_count,
        pow_bits=pow_bits,
        sender_pk=sender_pk,
        msg_id=msg_id,
        nonce=nonce,
        created_ms=created_ms,
        payload=payload,
        signature=signature if any(signature) else b"",
    )
