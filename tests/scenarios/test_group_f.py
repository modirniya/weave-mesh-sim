"""Group F privacy/security scenarios."""
import pytest

from sim.scenarios import (
    s31_traffic_analysis,
    s32_sender_anonymity,
    s33_recipient_unlinkability,
    s34_forward_secrecy,
)


@pytest.mark.scenario
def test_31():
    r = s31_traffic_analysis.run()
    assert s31_traffic_analysis.pass_criteria(r)


@pytest.mark.scenario
def test_32():
    r = s32_sender_anonymity.run()
    assert s32_sender_anonymity.pass_criteria(r)


@pytest.mark.scenario
def test_33():
    r = s33_recipient_unlinkability.run()
    assert s33_recipient_unlinkability.pass_criteria(r)


@pytest.mark.scenario
def test_34():
    r = s34_forward_secrecy.run()
    assert s34_forward_secrecy.pass_criteria(r)
