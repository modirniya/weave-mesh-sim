"""Group E edge-case scenarios."""
import pytest

from sim.scenarios import (
    s25_low_battery,
    s26_high_churn,
    s27_clock_skew,
    s28_message_storm,
    s29_large_payload,
    s30_cold_start,
)


@pytest.mark.scenario
@pytest.mark.slow
def test_25():
    r = s25_low_battery.run()
    assert s25_low_battery.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_26():
    r = s26_high_churn.run()
    assert s26_high_churn.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_27():
    r = s27_clock_skew.run()
    assert s27_clock_skew.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_28():
    r = s28_message_storm.run()
    assert s28_message_storm.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_29():
    r = s29_large_payload.run()
    assert s29_large_payload.pass_criteria(r)


@pytest.mark.scenario
def test_30():
    r = s30_cold_start.run()
    assert s30_cold_start.pass_criteria(r)
