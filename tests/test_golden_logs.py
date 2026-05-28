"""Golden-log regression tests for Group A scenarios (Path A pre-hardening).

These tests snapshot the event-kind sequence of each deterministic
small-N scenario. A change that alters protocol semantics — adding a new
kind, dropping one, changing relay order — surfaces as a diff against
the committed golden file.

What we capture per event (canonical form):
  - kind         (e.g. "publish", "relay")
  - node         (the local node id)
  - extras keys  (sorted; values intentionally omitted)

What we do NOT capture:
  - t            (real-valued; cross-machine drift is Phase 10's problem)
  - msg_id       (depends on os.urandom-derived nonces, varies per run)
  - extras values (often contain msg_id-derived hex strings)

Storage strategy: small logs (<=1000 events) are stored in full; larger
ones are stored as a SHA-256 hash plus per-kind counts. The hash catches
any regression; the per-kind counts give human-readable failure context.

To regenerate after an intentional protocol change:
    python -m tests.regen_golden_logs
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

import pytest

from mesh.transport import SimulatedTransport
from sim.scenarios import (
    s01_two_nodes_in_range,
    s02_linear_chain,
    s03_star_topology,
    s04_disconnected_partitions,
    s05_single_node_broadcast,
    s06_crypto_roundtrip,
)

GOLDEN_DIR = Path(__file__).parent / "golden_logs"
LARGE_THRESHOLD = 1000  # events; above this, store hash+counts only


def canonicalize_log(log_iter) -> list[dict]:
    """Stable, comparable representation of an event log."""
    out = []
    for e in log_iter:
        out.append({
            "kind": e.kind,
            "node": e.node,
            "extras": sorted(e.extra.keys()),
        })
    return out


def make_snapshot(canonical_events: list[dict]) -> dict:
    """Compact snapshot suitable for git-friendly storage."""
    blob = json.dumps(canonical_events, sort_keys=True).encode()
    digest = hashlib.sha256(blob).hexdigest()
    counts = dict(Counter(e["kind"] for e in canonical_events))
    snap: dict = {
        "version": 1,
        "event_count": len(canonical_events),
        "sha256": digest,
        "kind_counts": counts,
    }
    if len(canonical_events) <= LARGE_THRESHOLD:
        snap["events"] = canonical_events
    return snap


def compare_snapshots(actual: dict, expected: dict) -> str | None:
    """Return None on match; an explanation string on mismatch."""
    if actual["sha256"] == expected["sha256"]:
        return None
    parts = ["sha256 mismatch (semantic regression)"]
    if actual["event_count"] != expected["event_count"]:
        parts.append(
            f"  event_count: expected {expected['event_count']}, got {actual['event_count']}"
        )
    diff_kinds = []
    all_kinds = set(actual["kind_counts"]) | set(expected["kind_counts"])
    for k in sorted(all_kinds):
        ea = actual["kind_counts"].get(k, 0)
        ee = expected["kind_counts"].get(k, 0)
        if ea != ee:
            diff_kinds.append(f"  {k}: expected {ee}, got {ea}")
    if diff_kinds:
        parts.append("kind-count diffs:")
        parts.extend(diff_kinds)
    return "\n".join(parts)


SCENARIOS = [
    (s01_two_nodes_in_range, "s01.json"),
    (s02_linear_chain, "s02.json"),
    (s03_star_topology, "s03.json"),
    (s04_disconnected_partitions, "s04.json"),
    (s05_single_node_broadcast, "s05.json"),
    (s06_crypto_roundtrip, "s06.json"),
]


def _run_and_snapshot(mod) -> dict:
    SimulatedTransport.reset_registry()
    from sim import harness
    captured = []
    orig = harness.Lab.build

    def patched(**kw):
        c = orig(**kw)
        captured.append(c)
        return c

    harness.Lab.build = patched
    try:
        mod.run()
        ctx = captured[0]
        return make_snapshot(canonicalize_log(ctx.log))
    finally:
        harness.Lab.build = orig
        SimulatedTransport.reset_registry()


@pytest.mark.parametrize("mod,fname", SCENARIOS, ids=[name for _, name in SCENARIOS])
def test_golden_log_matches(mod, fname):
    actual = _run_and_snapshot(mod)
    golden_path = GOLDEN_DIR / fname
    if not golden_path.exists():
        pytest.fail(
            f"Golden missing: {golden_path}\n"
            f"Seed it with `python -m tests.regen_golden_logs`."
        )
    expected = json.loads(golden_path.read_text())
    msg = compare_snapshots(actual, expected)
    assert msg is None, (
        f"Golden-log regression for {fname}.\n{msg}\n"
        f"If this change is intentional, regenerate with "
        f"`python -m tests.regen_golden_logs` and review the diff carefully."
    )
