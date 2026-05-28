"""Anti-abuse mechanisms (spec §5.5).

All toggleable via NodeConfig flags. Each mechanism is a small dataclass
with a method the Node calls during ingress.
"""
from __future__ import annotations

import hashlib
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field


@dataclass
class RateLimitConfig:
    max_msgs_per_minute: int = 60
    window_s: float = 60.0


class RateLimiter:
    """Token-bucket-ish: at most N messages per identity per window."""

    def __init__(self, config: RateLimitConfig | None = None) -> None:
        self.config = config or RateLimitConfig()
        self._stamps: dict[bytes, deque[float]] = defaultdict(deque)

    def allow(self, sender_pk: bytes, now_s: float) -> bool:
        q = self._stamps[sender_pk]
        cutoff = now_s - self.config.window_s
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= self.config.max_msgs_per_minute:
            return False
        q.append(now_s)
        return True


@dataclass
class PoWConfig:
    """Proof-of-work difficulty: leading zero BITS required in
    hash(msg_id || pow_nonce). Difficulty 0 disables."""
    difficulty_bits: int = 0


def compute_pow(msg_id: bytes, difficulty_bits: int, max_iters: int = 10_000_000) -> bytes:
    """Find a pow_nonce (8 bytes) so that SHA256(msg_id || nonce) starts with
    `difficulty_bits` zero bits. Returns the nonce. Raises if exhausted."""
    if difficulty_bits <= 0:
        return b"\x00" * 8
    threshold_full_bytes = difficulty_bits // 8
    remainder = difficulty_bits % 8
    for i in range(max_iters):
        nonce = i.to_bytes(8, "big")
        h = hashlib.sha256(msg_id + nonce).digest()
        if all(b == 0 for b in h[:threshold_full_bytes]):
            if remainder == 0 or (h[threshold_full_bytes] >> (8 - remainder)) == 0:
                return nonce
    raise RuntimeError("PoW exhausted")


def verify_pow(msg_id: bytes, nonce: bytes, difficulty_bits: int) -> bool:
    if difficulty_bits <= 0:
        return True
    threshold_full_bytes = difficulty_bits // 8
    remainder = difficulty_bits % 8
    h = hashlib.sha256(msg_id + nonce).digest()
    if any(b != 0 for b in h[:threshold_full_bytes]):
        return False
    if remainder and (h[threshold_full_bytes] >> (8 - remainder)) != 0:
        return False
    return True


@dataclass
class ReputationConfig:
    bad_signal_threshold: int = 5  # downgrade after this many bad signals
    decay_per_good: int = 1
    max_score: int = 100


class Reputation:
    """Local per-peer score: each invalid message decrements; good message increments."""

    def __init__(self, config: ReputationConfig | None = None) -> None:
        self.config = config or ReputationConfig()
        self._scores: dict[bytes, int] = defaultdict(lambda: 50)

    def report_bad(self, peer_pk: bytes) -> None:
        self._scores[peer_pk] = max(0, self._scores[peer_pk] - self.config.bad_signal_threshold)

    def report_good(self, peer_pk: bytes) -> None:
        self._scores[peer_pk] = min(
            self.config.max_score, self._scores[peer_pk] + self.config.decay_per_good
        )

    def score(self, peer_pk: bytes) -> int:
        return self._scores.get(peer_pk, 50)

    def is_trusted(self, peer_pk: bytes, threshold: int = 10) -> bool:
        return self.score(peer_pk) >= threshold


@dataclass
class AntiAbuseConfig:
    rate_limit: RateLimitConfig | None = field(default_factory=RateLimitConfig)
    pow: PoWConfig | None = field(default_factory=PoWConfig)
    reputation: ReputationConfig | None = field(default_factory=ReputationConfig)
    enforce_signature_on_relay: bool = True  # already in NodeConfig; mirrored here for completeness
