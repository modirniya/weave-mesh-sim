# Contributing

Recipes for the common ways to modify the simulator. Each recipe
includes the tests that will break and how to update them.

Read `ARCHITECTURE.md` first if you haven't.

## How to add a scenario

1. Create `sim/scenarios/sNN_name.py`. Copy the structure of `s01_two_nodes_in_range.py`:
   - `NAME = "NN_name"`, `SEED = NN`
   - `@dataclass class Result:` with the fields your pass criteria need
   - `def run(seed: int = SEED) -> Result:`
   - `def pass_criteria(r: Result) -> bool:` — explicit, asserts, not just comments
   - `if __name__ == "__main__":` writes JSON + pretty + prints PASS/FAIL
2. Add to the appropriate group test file under `tests/scenarios/test_group_*.py`:
   ```python
   @pytest.mark.scenario  # plus @pytest.mark.slow if >5s
   def test_NN_name():
       r = sNN_name.run()
       assert sNN_name.pass_criteria(r)
   ```
3. Run the new test. Iterate.
4. Add to the imports + `SCENARIOS` list in `sim/run_all.py` so the
   full sweep includes it.

## How to add a new adversary

1. Create `mesh/adversary/your_attacker.py`. Subclass `Node`, override
   the methods that should misbehave (typically `_maybe_relay` or
   `_on_frame`).
2. Every misbehavior must call `self._emit("kind_name", ...)` —
   measurement is non-negotiable.
3. Register the new event kind in
   `mesh/protocol/event_schema.py::EVENT_SPECS` with category="adversary".
4. Export from `mesh/adversary/__init__.py`.
5. Add a unit test under `tests/test_adversary.py` proving the misbehavior
   actually happens.

## How to change a gossip parameter

The defaults in `GossipConfig` (mesh/protocol/gossip.py) are ADR 003.
Changing them invalidates findings.

Tests that will break:
- Any scenario relying on the previous probability — fix by setting
  explicit gossip params per-scenario via `NodeConfig`.
- `tests/test_golden_logs.py` — will diverge from committed hashes.
  After verifying the change is intentional, run:
  ```sh
  python -m tests.regen_golden_logs
  ```
  Review the diff carefully before committing.
- Maybe latency budgets in `docs/latency_budgets.md` — if the new
  parameter slows propagation, p99 budgets may need adjustment.

Don't forget: update ADR 003 to reflect the new default and rationale.
Update `docs/findings.md` if the change affects service-contract numbers.

## How to change channel parameters

`sim/channel.py::ChannelConfig` defaults are shared across all scenarios
that don't override. Changing them is a much bigger blast radius than
gossip parameters because every scenario's latency/loss profile changes.

Tests that will break:
- Probably all golden logs (event ordering shifts with new latency)
- Latency budget tests
- Possibly some delivery-rate gates

Recipe: change the defaults, run full suite, expect failures, audit
diffs, update per-scenario overrides where the new defaults are wrong,
regen golden logs.

## How to add a new event kind

1. Add an `EventSpec(...)` to `mesh/protocol/event_schema.py::EVENT_SPECS`
   with the kind, category, description, and extras tuple.
2. Bump `EVENT_SCHEMA_VERSION`:
   - Minor (1.0.0 → 1.1.0) if adding a new kind (backwards-compatible)
   - Major (1.0.0 → 2.0.0) if renaming or removing a kind, or changing
     extras semantics
3. The corpus-wide check in `tests/test_event_schema.py` will catch
   unregistered kinds; passing the test confirms registration.
4. If the new kind affects scenarios 1–6, regenerate golden logs.

## What invalidates the findings

These changes force re-running the full sweep AND re-issuing
`docs/findings.md`:

- Anything in `mesh/crypto/` — affects everything downstream
- Anything in `mesh/protocol/gossip.py` — affects every gossip scenario
- Anything in `sim/channel.py` — affects every latency/loss-sensitive
  scenario
- Anything in `sim/scheduler.py` — affects determinism
- Anything in `mesh/protocol/dedup.py` — affects message-store semantics
- Bumping `EVENT_SCHEMA_VERSION` major — consumers must check

If you change any of these:
1. Run full suite (`pytest`).
2. Run `python -m sim.run_all` to regenerate per-scenario JSON results.
3. Run `python -m sim.make_samples` to regenerate sample visualizations.
4. Update `docs/findings.md` (and v1.1 service contract table) with new
   numbers.
5. Tag a new version (`vX.Y.Z`).
6. Document the diff in `CHANGELOG.md`.

## What does NOT invalidate findings

- New scenarios (they're additive)
- New adversaries (additive)
- New tests
- Documentation changes
- Visualization tweaks
- New ADRs documenting past decisions

## When tests fail, before "fixing" the test

1. Read the failure message — most have explicit guidance
2. Check `docs/known_limitations.md` — the failure may be expected
3. Run `git log --since="1 week" -- path/to/file` — what changed?
4. Check `docs/decisions/` — is there an ADR explaining the contract?
5. Only after all of the above: regenerate fixtures / loosen budgets

Never "fix" a deterministic-failure test by adjusting the seed.

## Style

- No comments explaining WHAT the code does — the names should tell you
- Comments allowed (and encouraged) on WHY non-obvious choices
- Type hints on every public function
- `ruff check .` must be green before commit
- Tests live next to the code they test (`tests/test_<module>.py`)
- Scenarios get their own group file in `tests/scenarios/test_group_*.py`

## When in doubt

If a change feels load-bearing, write an ADR in `docs/decisions/NNN-title.md`
explaining the tradeoff before making it. This is cheap insurance and
the future maintainer (probably you) will thank you.
