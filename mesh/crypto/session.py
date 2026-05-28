"""X25519 ephemeral session keypair (spec §5.1)."""
from __future__ import annotations

from dataclasses import dataclass

from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

X25519_KEY_LEN = 32


@dataclass(frozen=True)
class SessionKeypair:
    private_bytes: bytes
    public_bytes: bytes

    @classmethod
    def generate(cls) -> SessionKeypair:
        sk = X25519PrivateKey.generate()
        pk = sk.public_key()
        return cls(
            private_bytes=sk.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()),
            public_bytes=pk.public_bytes(Encoding.Raw, PublicFormat.Raw),
        )

    def shared_secret(self, peer_public_bytes: bytes) -> bytes:
        if len(peer_public_bytes) != X25519_KEY_LEN:
            raise ValueError(f"peer public key must be {X25519_KEY_LEN} bytes")
        sk = X25519PrivateKey.from_private_bytes(self.private_bytes)
        peer = X25519PublicKey.from_public_bytes(peer_public_bytes)
        return sk.exchange(peer)
