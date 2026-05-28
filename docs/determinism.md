# Determinism guarantees (Path A Phase 10)

The simulator's outputs need to be reproducible — both for confidence in
findings and as a parity oracle for the eventual Kotlin port. This doc
specifies exactly what is and isn't guaranteed.

## What IS guaranteed

For any deterministic-by-design scenario (most of Group A, no random
mobility, no os.urandom-dependent timing):

- **Event ordering** — `(kind, node, sorted_extras_keys)` is identical
  across runs on the same machine, and across different machines with
  the same Python/scipy/cryptography major versions.
- **Event count per kind** — identical.
- **Pass/fail** of scenario pass criteria — identical given the same seed.

The golden-log tests (`tests/test_golden_logs.py`) enforce this for the
Group A scenarios; the SHA-256 hash of the canonical event sequence is
the oracle.

## What is NOT guaranteed

These can drift across machines, OS, or library versions:

- **Event timestamps** (`t` field) — depend on floating-point math in
  numpy's KDTree distance computations and on `random.uniform()` ordering;
  generally stable on the same Python version + scipy version, but
  cross-version drift is real.
- **`msg_id` values** — derived from `os.urandom()` nonces (not seeded).
  Two consecutive runs on the same machine produce different msg_ids.
  This is intentional (collision-resistant); never assert on msg_id.
- **matplotlib renderer output** — pixel-level diffs across matplotlib
  patch versions. Sample images in `visualizations/samples/` are
  regenerated as needed.
- **Scale scenarios (S07–S10)** — large enough event counts that any
  subtle nondeterminism (e.g. set iteration order on platforms where
  hash randomization differs) compounds. These run with seeded RNG but
  are not snapshot-tested.

## Cross-machine verification recipe

To verify the oracle on a new machine:

```sh
# install at the same Python/scipy/cryptography versions used by oracle
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# run the golden-log tests
pytest tests/test_golden_logs.py -v

# all 6 should pass
```

If a golden test fails on a machine where it has historically passed,
investigate before regenerating. Common causes:
- scipy version bump changing KDTree traversal order
- Python version bump changing dict/set iteration on edge cases
- cryptography library version bump (rare — they're scrupulous about it)

## Regenerating the oracle

Only after a deliberate, reviewed protocol change:

```sh
python -m tests.regen_golden_logs
```

Commit the new fixtures with a message explaining what changed in the
protocol. Bump `EVENT_SCHEMA_VERSION` in `mesh/protocol/event_schema.py`
if the schema (not just behavior) changed.

## What the Kotlin port should mirror

The same event sequence (kind, node, extras keys) should appear in the
Kotlin port's structured log when running the same scenario seed. The
exact timestamps will differ (different scheduler implementation), but
the *protocol behavior* — what happens in what order — must match. The
Kotlin parity test should hash the canonical sequence and compare to
the Python golden.
