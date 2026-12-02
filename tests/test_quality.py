from dataclasses import replace

from robosync.faults import drop_frames, inject_clock_drift, inject_clock_jump
from robosync.quality import build_quality_report, format_report
from robosync.sim import simulate_episode

START_NS = 1_700_000_000_000_000_000


def make_episode():
    # 10 seconds: 1000 joint samples, 300 camera frames, 7 events, 10 clock readings
    return simulate_episode(duration_s=10.0, start_ns=START_NS, seed=0)


def test_clean_episode_is_ok():
    report = build_quality_report(make_episode())
    assert report.ok
    assert report.issues == ()
    assert report.duration_s == 10.0
    for stats in report.streams:
        if stats.n_expected is not None:
            assert stats.n_received == stats.n_expected


def test_frames_dropped_in_the_middle_are_reported():
    ep = make_episode()
    ep = replace(ep, camera=tuple(drop_frames(ep.camera, [100, 101, 102])))
    report = build_quality_report(ep)
    assert not report.ok
    assert "camera: 3 frame(s) missing in 1 gap(s)" in report.issues


def test_leading_drop_is_caught_by_the_expected_count():
    # This is the limitation the dropped-frame detector alone could not see.
    ep = make_episode()
    ep = replace(ep, camera=tuple(drop_frames(ep.camera, [0, 1])))
    report = build_quality_report(ep)
    assert report.drops.gaps == ()
    assert "camera: 2 frame(s) missing at the start or end" in report.issues


def test_trailing_drop_is_caught_by_the_expected_count():
    ep = make_episode()
    ep = replace(ep, camera=tuple(drop_frames(ep.camera, [299])))
    report = build_quality_report(ep)
    assert "camera: 1 frame(s) missing at the start or end" in report.issues


def test_missing_joint_samples_are_reported():
    ep = make_episode()
    ep = replace(ep, joint=ep.joint[:-5])
    report = build_quality_report(ep)
    assert "joint: expected 1000 samples, got 995" in report.issues


def test_clock_jump_is_reported():
    ep = make_episode()
    ep = replace(ep, clock=tuple(inject_clock_jump(ep.clock, 5, -1_500_000_000)))
    report = build_quality_report(ep)
    assert "clock: wall clock jumped -1500 ms after reading 4" in report.issues


def test_large_drift_is_reported():
    ep = make_episode()
    ep = replace(ep, clock=tuple(inject_clock_drift(ep.clock, 250.0)))
    report = build_quality_report(ep)
    assert "clock: drift +250.0 ppm exceeds the 100 ppm limit" in report.issues


def test_small_drift_is_within_the_limit():
    ep = make_episode()
    ep = replace(ep, clock=tuple(inject_clock_drift(ep.clock, 50.0)))
    assert build_quality_report(ep).ok


def test_broken_monotonic_clock_becomes_an_issue_not_a_crash():
    ep = make_episode()
    broken = ep.clock[:5] + (ep.clock[2],) + ep.clock[5:]
    report = build_quality_report(replace(ep, clock=broken))
    assert "clock: monotonic clock went backwards; clock analysis is not possible" in report.issues
    assert report.clock.jumps == ()


def test_streams_starting_far_apart_are_reported():
    ep = make_episode()
    shifted = tuple(replace(f, t_ns=f.t_ns + 200_000_000) for f in ep.camera)
    report = build_quality_report(replace(ep, camera=shifted))
    assert "streams start 200.0 ms apart" in report.issues


def test_events_out_of_order_are_reported():
    ep = make_episode()
    events = list(ep.events)
    events[2], events[3] = (
        replace(events[2], t_ns=events[3].t_ns),
        replace(events[3], t_ns=events[2].t_ns),
    )
    report = build_quality_report(replace(ep, events=tuple(events)))
    assert not report.events_in_order
    assert "events: timestamps are not in order" in report.issues


def test_missing_task_window_is_reported_without_crashing():
    ep = replace(make_episode(), events=())
    report = build_quality_report(ep)
    assert "events: need task_start and task_end to know the episode window" in report.issues
    assert all(s.n_expected is None for s in report.streams)


def test_empty_clock_is_reported():
    ep = replace(make_episode(), clock=())
    report = build_quality_report(ep)
    assert "clock: no readings recorded" in report.issues


def test_format_report_for_a_clean_episode():
    text = format_report(build_quality_report(make_episode()))
    assert "Verdict: OK" in text
    assert "Issues:" not in text


def test_format_report_lists_the_issues():
    ep = make_episode()
    ep = replace(ep, camera=tuple(drop_frames(ep.camera, [100])))
    text = format_report(build_quality_report(ep))
    assert "Verdict: ISSUES FOUND (1)" in text
    assert "Issues:" in text
    assert "camera: 1 frame(s) missing in 1 gap(s)" in text

def test_two_problems_are_both_reported():
    ep = make_episode()
    ep = replace(
        ep,
        camera=tuple(drop_frames(ep.camera, [10, 11, 12])),
        clock=tuple(inject_clock_jump(ep.clock, 5, -1_500_000_000)),
    )
    report = build_quality_report(ep)
    assert len(report.issues) == 2
    assert not report.ok