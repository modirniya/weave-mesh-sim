"""Latency budget gates (Path A Phase 7).

Each scenario's p99 latency must stay under its budgeted value. See
`docs/latency_budgets.md` for the budgets and their rationale.

We don't re-run every scenario in this test (that would double CI time);
we re-run only a tractable subset and rely on existing scenario tests
catching most regressions. Scenarios with no meaningful latency to
measure are intentionally absent.
"""
from __future__ import annotations

import pytest

from sim.scenarios import (
    s01_two_nodes_in_range,
    s02_linear_chain,
    s03_star_topology,
    s07_stadium_60k_static,
    s10_disaster_zone,
    s28_message_storm,
    s30_cold_start,
)

# (scenario module, p99 budget in ms)
SCENARIOS = [
    (s01_two_nodes_in_range, 500),
    (s02_linear_chain, 2000),
    (s03_star_topology, 1500),
    (s07_stadium_60k_static, 30000),
    (s10_disaster_zone, 5000),
    (s28_message_storm, 5000),
    (s30_cold_start, 500),
]


@pytest.mark.parametrize("mod,budget_ms", SCENARIOS, ids=[m.NAME for m, _ in SCENARIOS])
@pytest.mark.scenario
@pytest.mark.slow
def test_latency_budget(mod, budget_ms):
    r = mod.run()
    p99 = r.metrics.latency_p99_ms
    assert p99 <= budget_ms, (
        f"{mod.NAME}: p99 latency {p99:.1f}ms exceeds budget {budget_ms}ms\n"
        f"See docs/latency_budgets.md for the rationale; investigate before "
        f"relaxing this number."
    )
