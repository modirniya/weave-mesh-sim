# ADR 001 — Sealed-box over Noise for unicast encryption

**Status:** accepted (Phase 1)

## Context
Spec §5.1 allows either Noise protocol or libsodium-style sealed boxes for
private unicast. Noise gives mutual authentication and full handshake state;
sealed boxes give one-shot encrypt-to-public-key with no prior handshake.

## Decision
Use **sealed boxes** (ephemeral X25519 + ChaCha20-Poly1305 + HKDF):
ephemeral senders avoid the round-trip a Noise handshake needs across a
high-latency, lossy mesh; the recipient's long-lived public key is enough.
Sender authentication is layered separately via the Ed25519 signature
already required on every message (§5.5), so we still get authenticated
encryption end-to-end without a handshake.

## Consequences
+ One-shot send: no handshake state per peer, suits gossip-routed unicast.
+ Natural forward secrecy on the sender side (ephemeral key discarded).
- No mutual key confirmation; recipient cannot prove freshness without
  application-level acks (we have those, §5.4).
- Replay resistance lives at the protocol layer (dedup + nonce), not in
  the crypto layer.

## Alternatives
**Noise XK / IK**: better for long-running sessions; overkill for the
one-shot pattern here. Revisit if we add a persistent peer channel mode.
