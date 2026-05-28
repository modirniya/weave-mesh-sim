"""Ed25519 long-lived identity keypair (spec §5.1)."""
from __future__ import annotations

from dataclasses import dataclass

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

PUBKEY_LEN = 32
PRIVKEY_LEN = 32
SIGNATURE_LEN = 64


@dataclass(frozen=True)
class Identity:
    """Long-lived identity. `public_bytes` is the on-wire form (32 bytes raw)."""

    private_bytes: bytes
    public_bytes: bytes

    @classmethod
    def generate(cls, seed: bytes | None = None) -> Identity:
        if seed is not None:
            if len(seed) != PRIVKEY_LEN:
                raise ValueError(f"seed must be {PRIVKEY_LEN} bytes")
            sk = Ed25519PrivateKey.from_private_bytes(seed)
        else:
            sk = Ed25519PrivateKey.generate()
        pk = sk.public_key()
        return cls(
            private_bytes=sk.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()),
            public_bytes=pk.public_bytes(Encoding.Raw, PublicFormat.Raw),
        )

    def sign(self, message: bytes) -> bytes:
        sk = Ed25519PrivateKey.from_private_bytes(self.private_bytes)
        return sk.sign(message)


def verify(public_bytes: bytes, message: bytes, signature: bytes) -> bool:
    if len(public_bytes) != PUBKEY_LEN or len(signature) != SIGNATURE_LEN:
        return False
    try:
        pk = Ed25519PublicKey.from_public_bytes(public_bytes)
        pk.verify(signature, message)
        return True
    except (InvalidSignature, ValueError):
        return False
