import pytest

from robosync.detect import analyze_clock
from robosync.faults import inject_clock_drift, inject_clock_jump
from robosync.sim import simulate_clock_samples

START_WALL_NS = 1_700_000_000_000_000_000


def clean_clock():
    # 60 seconds, one reading per second
    return simulate_clock_samples(duration_s=60.0, rate_hz=1, start_wall_ns=START_WALL_NS)


def test_clean_clocks_keep_a_constant_offset():
    offsets = {s.wall_ns - s.mono_ns for s in clean_clock()}
    assert len(offsets) == 1


def test_clean_clock_has_no_jumps_and_no_drift():
    report = analyze_clock(clean_clock())
    assert report.n_samples == 60
    assert report.jumps == ()
    assert report.drift_ppm == pytest.approx(0.0, abs=1e-9)


def test_forward_jump_is_found():
    samples = inject_clock_jump(clean_clock(), at_position=30, offset_ns=2_000_000_000)
    report = analyze_clock(samples)
    assert len(report.jumps) == 1
    assert report.jumps[0].after_seq == 29
    assert report.jumps[0].size_ns == 2_000_000_000
    assert report.drift_ppm == pytest.approx(0.0, abs=1e-9)


def test_backward_jump_makes_wall_time_go_backwards_and_is_found():
    samples = inject_clock_jump(clean_clock(), at_position=30, offset_ns=-1_500_000_000)
    assert samples[30].wall_ns < samples[29].wall_ns   # time really went backwards
    report = analyze_clock(samples)
    assert [j.size_ns for j in report.jumps] == [-1_500_000_000]


def test_positive_drift_is_estimated():
    samples = inject_clock_drift(clean_clock(), drift_ppm=100.0)
    report = analyze_clock(samples)
    assert report.jumps == ()
    assert report.drift_ppm == pytest.approx(100.0, abs=0.5)


def test_negative_drift_is_estimated():
    samples = inject_clock_drift(clean_clock(), drift_ppm=-50.0)
    report = analyze_clock(samples)
    assert report.jumps == ()
    assert report.drift_ppm == pytest.approx(-50.0, abs=0.5)


def test_jump_and_drift_together_are_separated():
    samples = inject_clock_drift(clean_clock(), drift_ppm=100.0)
    samples = inject_clock_jump(samples, at_position=30, offset_ns=2_000_000_000)
    report = analyze_clock(samples)
    assert len(report.jumps) == 1
    assert report.jumps[0].after_seq == 29
    assert report.jumps[0].size_ns == pytest.approx(2_000_000_000, abs=1_000_000)
    assert report.drift_ppm == pytest.approx(100.0, abs=0.5)


def test_small_step_below_threshold_is_not_reported_as_a_jump():
    # Known limitation: a 10 ms step is under the 50 ms threshold,
    # so it is absorbed into the drift estimate instead.
    samples = inject_clock_jump(clean_clock(), at_position=30, offset_ns=10_000_000)
    report = analyze_clock(samples)
    assert report.jumps == ()
    assert report.drift_ppm > 0


def test_custom_threshold_catches_the_small_step():
    samples = inject_clock_jump(clean_clock(), at_position=30, offset_ns=10_000_000)
    report = analyze_clock(samples, jump_threshold_ns=5_000_000)
    assert [j.size_ns for j in report.jumps] == [10_000_000]


def test_monotonic_clock_going_backwards_raises():
    samples = clean_clock()
    broken = samples[:10] + [samples[5]] + samples[10:]
    with pytest.raises(ValueError):
        analyze_clock(broken)


def test_empty_and_single_sample_do_not_crash():
    assert analyze_clock([]).n_samples == 0
    one = analyze_clock(clean_clock()[:1])
    assert one.jumps == ()
    assert one.drift_ppm == 0.0


def test_inject_clock_jump_rejects_bad_positions():
    samples = clean_clock()
    with pytest.raises(ValueError):
        inject_clock_jump(samples, at_position=0, offset_ns=1_000_000_000)
    with pytest.raises(ValueError):
        inject_clock_jump(samples, at_position=len(samples), offset_ns=1_000_000_000)


def test_two_jumps_found_in_order():
    samples = inject_clock_jump(clean_clock(), 15, 1_000_000_000)
    samples = inject_clock_jump(samples, 45, -3_000_000_000)
    report = analyze_clock(samples)
    assert [j.after_seq for j in report.jumps] == [14, 44]
    assert [j.size_ns for j in report.jumps] == [1_000_000_000, -3_000_000_000]