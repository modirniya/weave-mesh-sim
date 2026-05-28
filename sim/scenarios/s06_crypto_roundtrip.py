"""Scenario 06 — crypto_roundtrip: signed broadcast + encrypted unicast.

Two-part:
  (A) signed broadcast: sender signs; receiver verifies; forged-sig dropped.
  (B) encrypted unicast: sender encrypts to recipient pubkey; only the
      recipient decrypts; tampered ciphertext fails (epidemic + gradient).

The unicast half is exercised once Phase 7 lands. This scenario plugs in
each routing strategy via the same harness.
"""
from __future__ import annotations

from dataclasses import dataclass

from mesh.crypto import Identity, open_sealed, seal
from mesh.crypto.identity import PUBKEY_LEN
from mesh.protocol import FLAG_SIGNED, KIND_BROADCAST, Frame
from sim.harness import Lab
from sim.metrics import MetricsReport, collect
from sim.world import Position

NAME = "06_crypto_roundtrip"
SEED = 6


@dataclass
class Result:
    metrics: MetricsReport
    received: list[bytes]
    forged_dropped: bool
    sealed_roundtrip_ok: bool
    sealed_wrong_recipient_fails: bool


def run(seed: int = SEED) -> Result:
    ctx = Lab.build(positions={1: Position(0, 0), 2: Position(20, 0)}, seed=seed)
    ctx.prime_discovery()
    received: list[bytes] = []
    ctx.nodes[2].on_message(lambda f: received.append(f.payload))
    ctx.nodes[1].publish(b"signed broadcast")
    ctx.sched.run_until(1.0)

    # (A2) inject a forged-signature broadcast claiming to be from node 1
    imposter = Identity.generate(b"\xff" * 32)
    forged = Frame(
        kind=KIND_BROADCAST, ttl=8, flags=FLAG_SIGNED, hop_count=0, pow_bits=0,
        sender_pk=ctx.nodes[1].identity.public_bytes,
        msg_id=b"\xee" * 16, nonce=b"\x00" * 16, created_ms=0, payload=b"FORGED",
    )
    forged = forged.with_(signature=imposter.sign(forged.signing_bytes()))
    ctx.nodes[2]._on_frame(forged.to_bytes(), ctx.nodes[2].transport)  # type: ignore[arg-type]
    forged_dropped = any(e.kind == "drop_bad_signature" for e in ctx.log)

    # (B) sealed-box unicast roundtrip via session keys
    sender = ctx.nodes[1].session
    recipient = ctx.nodes[2].session
    sealed_bytes = seal(recipient.public_bytes, b"private message")
    sealed_ok = open_sealed(recipient.private_bytes, sealed_bytes) == b"private message"
    sealed_wrong_recipient_fails = False
    other = ctx.nodes[1].session  # sender's own keys
    try:
        open_sealed(other.private_bytes, sealed_bytes)
    except ValueError:
        sealed_wrong_recipient_fails = True

    metrics = collect(
        ctx.log, scenario=NAME, seed=seed, nodes=2, sim_duration_s=1.0,
        expected_recipients_per_msg=1,
    )
    return Result(
        metrics=metrics,
        received=received,
        forged_dropped=forged_dropped,
        sealed_roundtrip_ok=sealed_ok,
        sealed_wrong_recipient_fails=sealed_wrong_recipient_fails,
    )


def pass_criteria(r: Result) -> bool:
    return (
        r.received == [b"signed broadcast"]
        and r.forged_dropped
        and r.sealed_roundtrip_ok
        and r.sealed_wrong_recipient_fails
    )


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print("PASS" if pass_criteria(r) else "FAIL")
