import pytest

from robosync.detect import detect_dropped_frames
from robosync.faults import drop_frames
from robosync.sim import NS_PER_S, simulate_camera_frames

START_NS = 1_700_000_000_000_000_000


def clean():
    return simulate_camera_frames(duration_s=3.0, rate_hz=30, start_ns=START_NS)


def test_clean_stream_has_no_gaps():
    report = detect_dropped_frames(clean())
    assert report.gaps == ()
    assert report.n_missing == 0
    assert report.n_received == 90
    assert report.drop_ratio == 0.0


def test_single_dropped_frame_is_found():
    report = detect_dropped_frames(drop_frames(clean(), [10]))
    assert len(report.gaps) == 1
    assert report.gaps[0].after_frame_idx == 9
    assert report.gaps[0].missing_count == 1
    assert report.n_missing == 1
    assert report.n_received == 89


def test_burst_drop_is_one_gap():
    report = detect_dropped_frames(drop_frames(clean(), [20, 21, 22]))
    assert len(report.gaps) == 1
    assert report.gaps[0].after_frame_idx == 19
    assert report.gaps[0].missing_count == 3


def test_two_separate_drops_are_two_gaps_in_order():
    report = detect_dropped_frames(drop_frames(clean(), [5, 40, 41]))
    assert [g.after_frame_idx for g in report.gaps] == [4, 39]
    assert [g.missing_count for g in report.gaps] == [1, 2]
    assert report.n_missing == 3


def test_drop_frames_renumbers_seq_but_keeps_frame_idx():
    dropped = drop_frames(clean(), [10, 11])
    assert [f.seq for f in dropped] == list(range(88))
    idxs = [f.frame_idx for f in dropped]
    assert 10 not in idxs and 11 not in idxs


def test_gap_timestamps_span_the_missing_time():
    report = detect_dropped_frames(drop_frames(clean(), [10]))
    gap = report.gaps[0]
    span = gap.t_after_ns - gap.t_before_ns
    assert abs(span - 2 * NS_PER_S / 30) <= 2


def test_leading_drop_is_not_detectable_from_the_counter():
    # Known limitation: with no frame before the hole, there is no gap to see.
    report = detect_dropped_frames(drop_frames(clean(), [0]))
    assert report.gaps == ()


def test_duplicate_frame_counts_as_out_of_order():
    frames = clean()
    with_duplicate = frames[:5] + [frames[4]] + frames[5:]
    report = detect_dropped_frames(with_duplicate)
    assert report.out_of_order == 1
    assert report.gaps == ()


def test_empty_and_single_frame_do_not_crash():
    assert detect_dropped_frames([]).n_received == 0
    assert detect_dropped_frames(clean()[:1]).gaps == ()


def test_drop_frames_rejects_out_of_range_position():
    with pytest.raises(ValueError):
        drop_frames(clean(), [90])


def test_drop_ratio():
    report = detect_dropped_frames(drop_frames(clean(), range(10, 19)))
    assert report.n_missing == 9
    assert report.drop_ratio == pytest.approx(0.1)