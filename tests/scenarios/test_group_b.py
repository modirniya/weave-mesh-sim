"""Group B scale scenarios (slow)."""
import pytest

from sim.scenarios import (
    s07_stadium_60k_static,
    s08_festival_20k_random_walk,
    s09_urban_protest,
    s10_disaster_zone,
)


@pytest.mark.scenario
@pytest.mark.slow
def test_scenario_07_stadium():
    r = s07_stadium_60k_static.run()
    assert s07_stadium_60k_static.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_scenario_08_festival():
    r = s08_festival_20k_random_walk.run()
    assert s08_festival_20k_random_walk.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_scenario_09_urban_protest():
    r = s09_urban_protest.run()
    assert s09_urban_protest.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_scenario_10_disaster_zone():
    r = s10_disaster_zone.run()
    assert s10_disaster_zone.pass_criteria(r)
