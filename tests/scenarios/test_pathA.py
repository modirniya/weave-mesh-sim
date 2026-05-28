"""Path A scenarios (S35+)."""
import pytest

from sim.scenarios import s35_sybil_cliff


@pytest.mark.scenario
@pytest.mark.slow
def test_35_sybil_cliff():
    r = s35_sybil_cliff.run()
    assert s35_sybil_cliff.pass_criteria(r)
