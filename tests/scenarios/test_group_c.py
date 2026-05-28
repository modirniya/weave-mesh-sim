"""Group C mobility/partition scenarios."""
import pytest

from sim.scenarios import (
    s11_halftime_flow,
    s12_evacuation,
    s13_arrival_wave,
    s14_bridging_node,
    s15_partition_recovery,
)


@pytest.mark.scenario
@pytest.mark.slow
def test_scenario_11_halftime():
    r = s11_halftime_flow.run()
    assert s11_halftime_flow.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_scenario_12_evacuation():
    r = s12_evacuation.run()
    assert s12_evacuation.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_scenario_13_arrival_wave():
    r = s13_arrival_wave.run()
    assert s13_arrival_wave.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_scenario_14_bridging():
    r = s14_bridging_node.run()
    assert s14_bridging_node.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_scenario_15_partition_recovery():
    r = s15_partition_recovery.run()
    assert s15_partition_recovery.pass_criteria(r)
