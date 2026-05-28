"""Group D adversarial scenarios."""
import pytest

from sim.scenarios import (
    s16_sybil_1pct,
    s17_sybil_20pct,
    s18_spammer_flood,
    s19_blackhole_ring,
    s20_eclipse,
    s21_replay,
    s22_forgery,
    s23_bandwidth_flood,
    s24_mixed_adversary,
)


@pytest.mark.scenario
@pytest.mark.slow
def test_16():
    r = s16_sybil_1pct.run()
    assert s16_sybil_1pct.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_17():
    r = s17_sybil_20pct.run()
    assert s17_sybil_20pct.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_18():
    r = s18_spammer_flood.run()
    assert s18_spammer_flood.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_19():
    r = s19_blackhole_ring.run()
    assert s19_blackhole_ring.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_20():
    r = s20_eclipse.run()
    assert s20_eclipse.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_21():
    r = s21_replay.run()
    assert s21_replay.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_22():
    r = s22_forgery.run()
    assert s22_forgery.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_23():
    r = s23_bandwidth_flood.run()
    assert s23_bandwidth_flood.pass_criteria(r)


@pytest.mark.scenario
@pytest.mark.slow
def test_24():
    r = s24_mixed_adversary.run()
    assert s24_mixed_adversary.pass_criteria(r)
