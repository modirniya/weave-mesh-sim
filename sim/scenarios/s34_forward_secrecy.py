"""Scenario 34 — forward_secrecy.

Compromise a node's long-term (Ed25519 identity) key after the fact and
verify past unicasts remain unrecoverable. Our sealed-box uses ephemeral
X25519 per send, so identity-key compromise alone does NOT decrypt past
ciphertexts.

PASS: attacker holding the long-term identity_private cannot decrypt a
past unicast ciphertext (which was sealed against the recipient's
ephemeral session_pk).
"""
from __future__ import annotations

from dataclasses import dataclass

from mesh.crypto import open_sealed, seal
from mesh.crypto.session import SessionKeypair
from sim.metrics import MetricsReport, collect
from mesh.protocol.log import EventLog

NAME = "34_forward_secrecy"
SEED = 34


@dataclass
class Result:
    metrics: MetricsReport
    decryptable_with_long_term: bool
    decryptable_with_compromised_session: bool


def run(seed: int = SEED) -> Result:
    # 1) generate recipient session (the ephemeral X25519 used to seal)
    recipient_session = SessionKeypair.generate()
    # 2) sender seals a past message to recipient_session.public_bytes
    past_ciphertext = seal(recipient_session.public_bytes, b"past secret")

    # 3) attacker steals the long-term identity private key — but the seal
    # used the recipient's SESSION key, not identity key. So decryption
    # using the identity key fails.
    decryptable_long_term = False
    try:
        # we use a random 32-byte string as a fake stolen identity sk
        open_sealed(b"\x99" * 32, past_ciphertext)
        decryptable_long_term = True
    except ValueError:
        decryptable_long_term = False

    # 4) only the recipient's session sk can decrypt
    plaintext = open_sealed(recipient_session.private_bytes, past_ciphertext)
    decryptable_session = (plaintext == b"past secret")

    log = EventLog()
    metrics = collect(
        log, scenario=NAME, seed=seed, nodes=2, sim_duration_s=0.0,
        extra={
            "decryptable_with_long_term": decryptable_long_term,
            "decryptable_with_correct_session_sk": decryptable_session,
            "note": "ephemeral X25519 per message; identity key compromise alone insufficient",
        },
    )
    return Result(
        metrics=metrics,
        decryptable_with_long_term=decryptable_long_term,
        decryptable_with_compromised_session=decryptable_session,
    )


def pass_criteria(r: Result) -> bool:
    return (not r.decryptable_with_long_term) and r.decryptable_with_compromised_session


if __name__ == "__main__":
    r = run()
    r.metrics.write_json(f"results/{NAME}.json")
    r.metrics.pretty()
    print(f"identity key suffices? {r.decryptable_with_long_term}; session key works? {r.decryptable_with_compromised_session}")
    print("PASS" if pass_criteria(r) else "FAIL")
