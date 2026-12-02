import pytest

from dataclasses import FrozenInstanceError

from robosync.sim import NS_PER_S, simulate_joint_states

START_NS = 1_700_000_000_000_000_000  # یک زمان شروع ثابت، فقط برای تست‌ها


def make(seed=0, rate_hz=100, duration_s=2.0):
    return simulate_joint_states(
        duration_s=duration_s,
        rate_hz=rate_hz,
        start_ns=START_NS,
        seed=seed,
    )


def test_sample_count():
    assert len(make()) == 200


def test_sample_count_float_trap():
    
    assert len(make(duration_s=2.3)) == 230


def test_timestamps_strictly_increasing():
    samples = make()
    for a, b in zip(samples, samples[1:]):
        assert b.t_ns > a.t_ns


def test_spacing_matches_rate():
    samples = make(rate_hz=30, duration_s=3.0)
    ideal = NS_PER_S / 30
    for a, b in zip(samples, samples[1:]):
        assert abs((b.t_ns - a.t_ns) - ideal) <= 1


def test_deterministic_same_seed():
    assert make(seed=7) == make(seed=7)


def test_different_seed_differs():
    assert make(seed=1) != make(seed=2)


def test_invalid_rate_raises():
    with pytest.raises(ValueError):
        make(rate_hz=0)


def test_negative_duration_raises():
    with pytest.raises(ValueError):
        make(duration_s=-1.0)

def test_sample_is_immutable():
    sample = make()[0]              
    with pytest.raises(FrozenInstanceError):
        sample.t_ns = 0             