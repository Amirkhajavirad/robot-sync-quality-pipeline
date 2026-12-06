import random

import pytest

from robosync.real import RawMessage, build_recording
from robosync.realcheck import (
    analyze_timing,
    build_real_report,
    fit_offset,
    format_real_report,
)

JOINT = "/robot_left/state"
CAMERA = "/camera_global_left/image"
EVENTS = "/episode/events"
MS = 1_000_000
OFFSET_NS = 891_400 * MS      # the camera clock reads about 891 s ahead of the timeline


def steady(n, period_ns, start=0):
    return [start + i * period_ns for i in range(n)]


def make_recording(joint_times, camera_log, camera_capture=None, event_times=()):
    messages = [RawMessage(JOINT, t) for t in joint_times]
    for i, t in enumerate(camera_log):
        capture = None if camera_capture is None else camera_capture[i]
        messages.append(RawMessage(CAMERA, t, payload_ns=capture))
    messages += [RawMessage(EVENTS, t, label=f"event_{i}") for i, t in enumerate(event_times)]
    return build_recording("ep", messages)


def clean_recording(n_camera=240):
    start = 1_000 * MS
    joint = steady(8 * 200, 5 * MS, start)
    camera_log = [start + round(i * 1e9 / 30) for i in range(n_camera)]
    capture = [t + OFFSET_NS for t in camera_log]
    return make_recording(joint, camera_log, capture)


# --- analyze_timing ---------------------------------------------------------


def test_steady_stream_has_no_gaps_and_the_right_rate():
    t = analyze_timing(steady(400, 5 * MS))
    assert t.gaps == ()
    assert t.n_missing == 0
    assert t.median_gap_ns == 5 * MS
    assert t.rate_hz == pytest.approx(200.0)


def test_rate_is_measured_not_assumed():
    t = analyze_timing(steady(1001, 4_975_000))  # 201.0 Hz
    assert t.rate_hz == pytest.approx(201.005, abs=0.01)


def test_messages_missing_in_a_row_are_one_gap():
    times = [t for i, t in enumerate(steady(100, 5 * MS)) if i not in (50, 51)]
    t = analyze_timing(times)
    assert len(t.gaps) == 1
    assert t.gaps[0].after_seq == 49
    assert t.gaps[0].n_missing == 2
    assert t.n_missing == 2


def test_two_separate_gaps_are_both_found():
    times = [t for i, t in enumerate(steady(100, 5 * MS)) if i not in (20, 70, 71, 72)]
    t = analyze_timing(times)
    assert [g.n_missing for g in t.gaps] == [1, 3]


def test_unsorted_timestamps_are_sorted_first():
    times = steady(50, 5 * MS)
    random.Random(3).shuffle(times)
    assert analyze_timing(times).gaps == ()


def test_too_few_timestamps_is_an_error():
    with pytest.raises(ValueError, match="at least 3"):
        analyze_timing([0, 5, 10][:2])


def test_timestamps_that_do_not_advance_are_an_error():
    with pytest.raises(ValueError, match="do not advance"):
        analyze_timing([7, 7, 7, 7])


def test_a_late_message_that_is_followed_by_a_catch_up_looks_like_missing_messages():
    # Documents the limit of gap counting on arrival times: nothing was lost here.
    times = steady(10, 5 * MS) + [67 * MS, 68 * MS] + steady(10, 5 * MS, 70 * MS)
    t = analyze_timing(times)
    assert t.n_missing == 3


# --- fit_offset -------------------------------------------------------------


def test_constant_offset_has_no_drift_and_no_jitter():
    log = steady(100, 33 * MS)
    fit = fit_offset(log, [t + OFFSET_NS for t in log])
    assert fit.median_ns == OFFSET_NS
    assert fit.jitter_ns == 0
    assert fit.drift_ppm == pytest.approx(0.0, abs=1e-6)


def test_a_drifting_clock_gives_the_drift_in_ppm():
    log = steady(300, 33 * MS)
    capture = [t + OFFSET_NS + round(t * 300e-6) for t in log]  # runs 300 ppm fast
    fit = fit_offset(log, capture)
    assert fit.drift_ppm == pytest.approx(300.0, rel=0.01)
    assert fit.drift_se_ppm < 1.0


def test_frames_without_a_capture_time_are_left_out_of_the_fit():
    log = steady(10, 33 * MS)
    capture = [t + OFFSET_NS for t in log]
    capture[4] = None
    assert fit_offset(log, capture).n == 9


def test_the_fit_needs_three_frames_with_a_capture_time():
    with pytest.raises(ValueError, match="at least 3"):
        fit_offset([0, 1, 2], [5, 6, None])


# --- build_real_report ------------------------------------------------------


def test_a_clean_real_looking_recording_is_ok():
    report = build_real_report(clean_recording(), joint_rate_hz=200, camera_rate_hz=30)
    assert report.ok
    assert report.joint.rate_hz == pytest.approx(200.0)
    assert report.camera_capture.n_missing == 0
    assert report.offset.median_ns == OFFSET_NS


def test_the_event_window_is_not_used_so_streams_longer_than_it_are_fine():
    start = 1_000 * MS
    recording = make_recording(
        steady(8 * 200, 5 * MS, start),
        [start + round(i * 1e9 / 30) for i in range(240)],
        [start + round(i * 1e9 / 30) + OFFSET_NS for i in range(240)],
        event_times=[start + 10 * MS, start + 7_600 * MS],  # shorter than the streams
    )
    assert build_real_report(recording, joint_rate_hz=200, camera_rate_hz=30).ok


def test_a_frame_missing_in_capture_time_is_reported():
    start = 1_000 * MS
    kept = [i for i in range(240) if i != 100]
    log = [start + round(i * 1e9 / 30) for i in kept]
    recording = make_recording(steady(1600, 5 * MS, start), log, [t + OFFSET_NS for t in log])
    report = build_real_report(recording)
    assert "camera: 1 frame(s) missing in 1 gap(s) (capture timestamps)" in report.issues


def test_arrival_jitter_with_clean_capture_times_is_not_a_missing_frame():
    start = 1_000 * MS
    capture_clean = [start + round(i * 1e9 / 30) for i in range(240)]
    arrival = list(capture_clean)
    arrival[100] += 40 * MS   # frame 100 arrives late, then 101 follows right behind
    arrival[101] = arrival[100] + 1 * MS
    recording = make_recording(
        steady(1600, 5 * MS, start), arrival, [t + OFFSET_NS for t in capture_clean]
    )
    report = build_real_report(recording)
    assert report.camera_arrival.n_missing >= 1
    assert report.camera_capture.n_missing == 0
    assert report.ok


def test_a_wrong_rate_is_reported():
    recording = make_recording(steady(1200, 20 * MS // 3), steady(240, 33 * MS))  # joint ~150 Hz
    report = build_real_report(recording, joint_rate_hz=200)
    assert any(issue.startswith("joint: measured rate") for issue in report.issues)


def test_a_long_stall_in_the_joint_stream_is_reported():
    times = steady(300, 5 * MS) + steady(300, 5 * MS, 300 * 5 * MS + 60 * MS)
    recording = make_recording(times, steady(240, 33 * MS))
    report = build_real_report(recording)
    assert "joint: stall of 65.0 ms after sample 299" in report.issues


def test_a_few_missing_capture_times_are_reported_and_disable_the_capture_checks():
    start = 0
    log = [start + round(i * 1e9 / 30) for i in range(60)]
    capture = [t + OFFSET_NS for t in log]
    capture[10] = None
    report = build_real_report(make_recording(steady(400, 5 * MS), log, capture))
    assert "camera: 1 frame(s) have no capture timestamp" in report.issues
    assert report.camera_capture is None
    assert report.offset is None


def test_a_short_noisy_episode_cannot_prove_a_small_drift():
    rng = random.Random(0)
    log = [round(i * 1e9 / 30) for i in range(240)]                      # 8 s
    capture = [t + OFFSET_NS + round(t * 150e-6) + rng.randint(-40, 40) * MS for t in log]
    report = build_real_report(make_recording(steady(1600, 5 * MS), log, capture))
    assert report.offset.drift_se_ppm > 150
    assert not report.drift_judged
    assert not any("camera clock" in issue for issue in report.issues)


def test_a_long_episode_can_prove_the_same_drift():
    rng = random.Random(0)
    log = [round(i * 1e9 / 30) for i in range(18_000)]                   # 10 minutes
    capture = [t + OFFSET_NS + round(t * 150e-6) + rng.randint(-40, 40) * MS for t in log]
    report = build_real_report(make_recording(steady(1600, 5 * MS), log, capture))
    assert report.drift_judged
    assert report.offset.drift_ppm == pytest.approx(150.0, abs=5.0)
    assert any(issue.startswith("camera clock: drift +1") for issue in report.issues)


def test_the_text_report_shows_the_verdict_and_the_issues():
    start = 1_000 * MS
    kept = [i for i in range(240) if i != 100]
    log = [start + round(i * 1e9 / 30) for i in kept]
    recording = make_recording(steady(1600, 5 * MS, start), log, [t + OFFSET_NS for t in log])
    text = format_real_report(build_real_report(recording))
    assert "Verdict: ISSUES FOUND (1)" in text
    assert "Camera by capture time:" in text
    assert "  - camera: 1 frame(s) missing" in text


def test_the_text_report_of_a_clean_recording_says_ok():
    text = format_real_report(build_real_report(clean_recording()))
    assert "Verdict: OK" in text
    assert "Issues:" not in text


def test_a_camera_without_any_capture_times_is_checked_by_arrival_only():
    report = build_real_report(make_recording(steady(400, 5 * MS), steady(60, 33 * MS)))
    assert report.camera_capture is None
    assert report.offset is None
    assert report.ok
    assert "Camera by capture time: not available" in format_real_report(report)

def test_a_short_episode_is_never_judged_for_drift_even_without_noise():
    log = steady(240, 33 * MS)                                           # 8 s
    capture = [t + OFFSET_NS + round(t * 2000e-6) for t in log]          # 2000 ppm, no noise
    report = build_real_report(make_recording(steady(1600, 5 * MS), log, capture))
    assert not report.drift_judged
    assert not any("camera clock" in issue for issue in report.issues)
    assert "drift not judged" in format_real_report(report)


def test_the_joint_line_does_not_claim_missing_messages():
    # Bursty stamps: many gaps are 1.5x the median, but nothing is lost.
    times, t = [], 0
    for i in range(600):
        t += 3 * MS if i % 2 == 0 else 7 * MS
        times.append(t)
    text = format_real_report(build_real_report(make_recording(times, steady(240, 33 * MS))))
    joint_line = next(line for line in text.splitlines() if line.startswith("Joint:"))
    assert "could hold" not in joint_line
    assert "stalls (over 10x the median gap): 0" in joint_line


def test_capture_gaps_are_listed_with_their_position():
    kept = [i for i in range(240) if i != 100]
    log = [round(i * 1e9 / 30) for i in kept]
    recording = make_recording(steady(1600, 5 * MS), log, [t + OFFSET_NS for t in log])
    text = format_real_report(build_real_report(recording))
    assert "capture gap after frame 99" in text