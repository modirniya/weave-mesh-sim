"""Event-log schema — the simulator's public contract for what events mean.

The structured event log (`mesh/protocol/log.py`) is the simulator's ground
truth for metrics, determinism, and Kotlin parity tests. The exact set of
event kinds and their semantics is therefore a versioned contract — adding
or removing a kind, or changing what `extra` fields it carries, requires a
schema bump and an update to the golden-log fixtures.

Any new `_emit(kind=...)` call must add `kind` to `CANONICAL_EVENT_KINDS`
below and document it in the table. Tests enforce this:

    tests/test_event_schema.py::test_no_unregistered_event_kinds

Versioning follows semver:
  - patch: documentation-only changes
  - minor: ADD a new event kind (backwards compatible)
  - major: REMOVE or RENAME an event kind, or change extra-field semantics
"""
from __future__ import annotations

from dataclasses import dataclass

EVENT_SCHEMA_VERSION = "1.0.0"
"""Bump this whenever CANONICAL_EVENT_KINDS or the event semantics change."""


@dataclass(frozen=True)
class EventSpec:
    kind: str
    category: str  # "lifecycle" | "ingress" | "egress" | "drop" | "adversary" | "antiabuse"
    description: str
    extras: tuple[str, ...] = ()  # extra fields this event carries


# --- the canonical registry ------------------------------------------------

EVENT_SPECS: tuple[EventSpec, ...] = (
    # ---- lifecycle ----
    EventSpec("publish",          "lifecycle", "Local node published a broadcast."),
    EventSpec("publish_unicast",  "lifecycle", "Local node sent a unicast (pre-routing)."),
    EventSpec("hold_unicast",     "lifecycle", "Unicast held in store-and-forward (no peers)."),
    EventSpec("retry_held",       "lifecycle", "Held unicast attempted re-broadcast on reconnect."),
    EventSpec("send_ack",         "lifecycle", "Recipient sent an encrypted ack for a unicast.",
              extras=("ack_for",)),
    EventSpec("receive_ack",      "lifecycle", "Original sender received an ack.", extras=("ack_for",)),
    EventSpec("deliver_unicast",  "lifecycle", "A unicast addressed to us was decrypted and delivered."),

    # ---- ingress (good cases) ----
    EventSpec("receive_new",      "ingress",   "Newly-seen frame received.",
              extras=("frame_kind", "hop")),
    EventSpec("receive_dup",      "ingress",   "Duplicate frame received (already in dedup)."),

    # ---- egress ----
    EventSpec("relay",            "egress",    "Broadcast frame re-broadcast to neighbors.",
              extras=("hop",)),
    EventSpec("relay_unicast",    "egress",    "Unicast frame forwarded toward recipient.",
              extras=("hop",)),
    EventSpec("suppress",         "egress",    "Gossip policy declined to relay (counter/probability).",
              extras=("heard", "ttl_left")),
    EventSpec("suppress_low_battery", "egress","Relay declined because local battery below threshold.",
              extras=("level",)),

    # ---- drops at ingress validation ----
    EventSpec("drop_parse_error", "drop",      "Wire-format parse failed.", extras=("error",)),
    EventSpec("drop_bad_sender_pk","drop",     "sender_pk length is invalid."),
    EventSpec("drop_bad_signature","drop",     "Ed25519 signature verification failed."),
    EventSpec("drop_bad_pow",     "drop",      "Proof-of-work verification failed."),
    EventSpec("drop_rate_limited","drop",      "Sender exceeded rate limit window."),
    EventSpec("drop_low_reputation","drop",    "Sender's reputation score below trust threshold."),
    EventSpec("drop_undecryptable","drop",     "Unicast addressed to us but decryption failed."),
    EventSpec("drop_ttl_zero",    "drop",      "Frame TTL reached zero before forwarding."),

    # ---- antiabuse / housekeeping ----
    EventSpec("ack_skipped_no_session_pk","antiabuse",
              "Cannot ack: original sender's session pk unknown."),

    # ---- adversary signals (only emitted by mesh/adversary/*) ----
    EventSpec("blackhole_drop",   "adversary", "BlackHoleNode swallowed a frame."),
    EventSpec("grayhole_drop",    "adversary", "GrayHoleNode selectively dropped."),
    EventSpec("eclipse_drop",     "adversary", "EclipseAttackerNode refused to relay a victim."),
    EventSpec("spam_publish",     "adversary", "SpammerNode emitted a spam broadcast."),
    EventSpec("replay_capture",   "adversary", "ReplayAttackerNode captured a frame."),
    EventSpec("replay_burst",     "adversary", "ReplayAttackerNode replayed its corpus.",
              extras=("count",)),
    EventSpec("forgery_emit",     "adversary", "ForgeryAttackerNode sent a frame with mismatched sig."),
    EventSpec("bandwidth_flood",  "adversary", "BandwidthFlooderNode emitted a junk frame."),
)

CANONICAL_EVENT_KINDS: frozenset[str] = frozenset(spec.kind for spec in EVENT_SPECS)
"""All event kinds the simulator may emit. Validated by test_event_schema."""

SPECS_BY_KIND: dict[str, EventSpec] = {spec.kind: spec for spec in EVENT_SPECS}


def is_canonical(kind: str) -> bool:
    return kind in CANONICAL_EVENT_KINDS
