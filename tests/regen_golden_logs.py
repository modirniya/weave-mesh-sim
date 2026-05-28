"""Regenerate golden-log fixtures for Group A scenarios.

Run as: python -m tests.regen_golden_logs

This script is a deliberate human action — it overwrites committed
fixtures. Never wire it into CI. Run it only after you've intentionally
changed protocol semantics and reviewed the diff.
"""
from __future__ import annotations

import json

from tests.test_golden_logs import (
    GOLDEN_DIR,
    LARGE_THRESHOLD,
    SCENARIOS,
    _run_and_snapshot,
)


def main():
    GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    for mod, fname in SCENARIOS:
        path = GOLDEN_DIR / fname
        snap = _run_and_snapshot(mod)
        path.write_text(json.dumps(snap, indent=2, sort_keys=True))
        tag = "" if "events" in snap else f"  (hash-only, >{LARGE_THRESHOLD} events)"
        print(f"wrote {path}  ({snap['event_count']} events){tag}")


if __name__ == "__main__":
    main()
