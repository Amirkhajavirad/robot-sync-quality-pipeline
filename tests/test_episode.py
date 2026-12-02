import pytest

from robosync.sim import (
    EVENT_SEQUENCE,
    NS_PER_S,
    simulate_camera_frames,
    simulate_episode,
    simulate_task_events,
)

START_NS = 1_700_000_000_000_000_000


def test_camera_frame_count():
    frames = simulate_camera_frames(duration_s=3.0, rate_hz=30, start_ns=START_NS)
    assert len(frames) == 90


def test_camera_spacing_matches_rate():
    frames = simulate_camera_frames(duration_s=3.0, rate_hz=30, start_ns=START_NS)
    ideal = NS_PER_S / 30
    for a, b in zip(frames, frames[1:]):
        assert abs((b.t_ns - a.t_ns) - ideal) <= 1


def test_camera_invalid_rate_raises():
    with pytest.raises(ValueError):
        simulate_camera_frames(duration_s=3.0, rate_hz=0, start_ns=START_NS)


def test_events_names_in_order():
    events = simulate_task_events(duration_s=3.0, start_ns=START_NS, seed=0)
    names = [e.name for e in events]
    assert names == ["task_start", *EVENT_SEQUENCE, "task_end"]


def test_events_start_and_end_times():
    events = simulate_task_events(duration_s=3.0, start_ns=START_NS, seed=0)
    assert events[0].t_ns == START_NS
    assert events[-1].t_ns == START_NS + 3 * NS_PER_S


def test_events_strictly_increasing():
    events = simulate_task_events(duration_s=3.0, start_ns=START_NS, seed=0)
    for a, b in zip(events, events[1:]):
        assert b.t_ns > a.t_ns


def test_events_deterministic_and_seed_sensitive():
    a = simulate_task_events(3.0, START_NS, seed=5)
    b = simulate_task_events(3.0, START_NS, seed=5)
    c = simulate_task_events(3.0, START_NS, seed=6)
    assert a == b
    assert a != c


def test_episode_stream_sizes():
    ep = simulate_episode(duration_s=3.0, start_ns=START_NS, seed=0)
    assert len(ep.joint) == 300
    assert len(ep.camera) == 90
    assert len(ep.events) == 7


def test_episode_streams_share_start_time():
    ep = simulate_episode(duration_s=3.0, start_ns=START_NS, seed=0)
    assert ep.joint[0].t_ns == ep.camera[0].t_ns == ep.events[0].t_ns == START_NS


def test_episode_deterministic():
    a = simulate_episode(3.0, START_NS, seed=3)
    b = simulate_episode(3.0, START_NS, seed=3)
    assert a == b

def test_camera_frame_idx_matches_seq():
    frames = simulate_camera_frames(duration_s=3.0, rate_hz=30, start_ns=START_NS)
    assert all(f.frame_idx == f.seq for f in frames)


def test_episode_has_clock_stream():
    ep = simulate_episode(duration_s=3.0, start_ns=START_NS, seed=0)
    assert len(ep.clock) == 3
    assert ep.clock[0].wall_ns == START_NS