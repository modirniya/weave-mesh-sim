"""Bloom-filter dedup (spec §5.3).

A simple counting-free bloom filter; once a bit is set it stays set within
a window. We rotate two filters (current + previous) so old IDs eventually
expire without a clear operation that would drop in-flight checks.
"""
from __future__ import annotations

import hashlib
from math import ceil, log


class BloomDedup:
    def __init__(self, capacity: int = 50_000, false_positive_rate: float = 0.001) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        # standard sizing
        self._m = max(64, int(ceil(-(capacity * log(false_positive_rate)) / (log(2) ** 2))))
        self._k = max(1, int(round((self._m / capacity) * log(2))))
        self._bits_a = bytearray((self._m + 7) // 8)
        self._bits_b = bytearray((self._m + 7) // 8)
        self._count_a = 0
        self._count_b = 0
        self._capacity = capacity

    def _hashes(self, key: bytes) -> list[int]:
        h = hashlib.blake2b(key, digest_size=16).digest()
        # split into k 32-bit slices via incremental hashing
        out = []
        seed = h
        for i in range(self._k):
            seed = hashlib.blake2b(seed + bytes([i]), digest_size=8).digest()
            n = int.from_bytes(seed, "big")
            out.append(n % self._m)
        return out

    def seen(self, key: bytes) -> bool:
        """Return True if key has been added; record it as well.

        Checks both current and previous filters; only inserts into current.
        """
        hashes = self._hashes(key)
        in_a = all((self._bits_a[b // 8] >> (b % 8)) & 1 for b in hashes)
        in_b = all((self._bits_b[b // 8] >> (b % 8)) & 1 for b in hashes)
        if in_a or in_b:
            return True
        for b in hashes:
            self._bits_a[b // 8] |= 1 << (b % 8)
        self._count_a += 1
        if self._count_a > self._capacity:
            self._bits_b = self._bits_a
            self._bits_a = bytearray((self._m + 7) // 8)
            self._count_b = self._count_a
            self._count_a = 0
        return False
