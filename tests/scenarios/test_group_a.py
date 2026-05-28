"""Group A scenarios as pytest tests — each scenario's pass criteria is asserted."""
import pytest

from sim.scenarios import (
    s01_two_nodes_in_range,
    s02_linear_chain,
    s03_star_topology,
    s04_disconnected_partitions,
    s05_single_node_broadcast,
    s06_crypto_roundtrip,
)


@pytest.mark.scenario
def test_scenario_01_two_nodes():
    r = s01_two_nodes_in_range.run()
    assert s01_two_nodes_in_range.pass_criteria(r)


@pytest.mark.scenario
def test_scenario_02_linear_chain():
    r = s02_linear_chain.run()
    assert s02_linear_chain.pass_criteria(r)


@pytest.mark.scenario
def test_scenario_03_star_topology():
    r = s03_star_topology.run()
    assert s03_star_topology.pass_criteria(r)


@pytest.mark.scenario
def test_scenario_04_disconnected_partitions():
    r = s04_disconnected_partitions.run()
    assert s04_disconnected_partitions.pass_criteria(r)


@pytest.mark.scenario
def test_scenario_05_single_node_broadcast():
    r = s05_single_node_broadcast.run()
    assert s05_single_node_broadcast.pass_criteria(r)


@pytest.mark.scenario
def test_scenario_06_crypto_roundtrip():
    r = s06_crypto_roundtrip.run()
    assert s06_crypto_roundtrip.pass_criteria(r)
