# Changelog

## [Unreleased] — Path A in progress

### Pre-hardening
- **Event-log schema frozen at v1.0.0** (`mesh/protocol/event_schema.py`).
  All 30 canonical event kinds documented in a versioned registry. The
  schema version is now exposed via `EventLog.schema_version` and embedded
  in every `MetricsReport` (`event_schema_version` field).
- **Golden-log regression tests** for Group A scenarios under
  `tests/golden_logs/`. Hybrid storage: full sequence for small logs,
  SHA-256 + per-kind counts for large ones. Regenerate via
  `python -m tests.regen_golden_logs`.
- **EventLog strict mode** (`EventLog(validate_kinds=True)`) raises on
  unregistered event kinds. Default-off so research code isn't blocked;
  tests run with it on across the scenario corpus.

### Tag stream
- `v1.0-reference` (commit f007634) — spec-complete reference

## v1.0-reference — 2026-05-27

### Built
- Spec-complete implementation of the mesh networking simulator per
  `mesh-network-simulation-spec.md`
- 34 scenarios (Groups A–F), all passing their declared pass criteria
- 153 pytest tests (unit + property + scenario)
- 89% coverage on `mesh/` protocol core (target was ≥80%)
- ~100s wall time for the full 34-scenario sweep
- Real `cryptography` library throughout — Ed25519 identity, X25519
  session, sealed-box unicast envelopes
- KDTree-indexed world for O(log n) range queries at scale
- Custom heap discrete-event scheduler with insertion-order tie-break

### Bugs caught during build (worth remembering)
1. MAC tx-slot held open 500ms (was a guess); tightened to 20ms to match
   realistic Wi-Fi frame durations. Without this, scale scenarios
   delivered 5% instead of 95%.
2. Bloom filter rotation dropped recently-added entries — fixed by
   checking both halves before insertion.
3. Frame signature originally covered `ttl`/`hop_count` (mutate per hop)
   — first relay always failed. Excluded mutable fields from signed area.
4. `open_unicast` asserted `kind == KIND_UNICAST`, rejecting ACKs.
5. Dynamic node spawns after `prime_discovery()` were never observed —
   add explicit re-prime before late publishes.

### Architecture decisions
- ADR 001: sealed-box over full Noise (one-shot, ephemeral X25519 per send)
- ADR 002: custom heap scheduler over simpy / asyncio (determinism)
- ADR 003: gossip defaults (p=0.7, k=3, ttl=16); tunable per scenario
- ADR 004: EpidemicRouter as default; GradientRouter opt-in

### What was proven
- Forward secrecy: identity-key compromise alone cannot decrypt past
  unicasts (scenario 34)
- Signature verify on every relay, not just at the sink (spec §5.5)
- Determinism: same seed → byte-identical event ordering on this machine

### Known limitations (documented, not bugs)
See `docs/known_limitations.md` for the full table. Headlines:
- No traffic-analysis resistance (sender_pk + recipient_pk in cleartext
  by design — required for sig verify and routing)
- Closed ring of black holes around a victim isolates them (no protocol fix)
- Sub-3-neighbour density makes cross-partition delivery physically impossible

### Tag
This release is preserved at `v1.0-reference`. Findings in
`docs/findings.md` were produced by this exact tag.
