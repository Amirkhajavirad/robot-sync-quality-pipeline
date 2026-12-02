from dataclasses import replace

import pytest

from robosync.replay import iter_timeline, replay
from robosync.sim import simulate_episode

START_NS = 1_700_000_000_000_000_000


def make_episode():
    # 3 seconds: 300 joint samples, 90 camera frames, 7 events
    return simulate_episode(duration_s=3.0, start_ns=START_NS, seed=0)


def run_replay(episode, **kwargs):
    lines = []
    delays = []
    count = replay(episode, emit=lines.append, sleep=delays.append, **kwargs)
    return count, lines, delays


def test_timeline_contains_every_item_of_the_three_streams():
    assert len(list(iter_timeline(make_episode()))) == 300 + 90 + 7


def test_timeline_is_sorted_by_time():
    times = [item.t_ns for item in iter_timeline(make_episode())]
    assert times == sorted(times)


def test_timeline_starts_with_task_start_and_ends_with_task_end():
    items = list(iter_timeline(make_episode()))
    assert (items[0].stream, items[0].label) == ("event", "task_start")
    assert (items[-1].stream, items[-1].label) == ("event", "task_end")


def test_clock_readings_are_not_part_of_the_timeline():
    streams = {item.stream for item in iter_timeline(make_episode())}
    assert streams == {"event", "camera", "joint"}


def test_replay_emits_every_item_and_returns_the_count():
    count, lines, _ = run_replay(make_episode(), speed=float("inf"))
    assert count == 397
    assert len(lines) == 397


def test_replay_can_filter_streams():
    count, lines, _ = run_replay(make_episode(), speed=float("inf"), streams={"event"})
    assert count == 7
    assert all(" event " in line for line in lines)


def test_replay_limit_stops_early():
    count, lines, _ = run_replay(make_episode(), speed=float("inf"), limit=5)
    assert count == 5
    assert len(lines) == 5


def test_replay_pauses_add_up_to_the_episode_length_divided_by_speed():
    _, _, delays = run_replay(make_episode(), speed=2.0, streams={"event"})
    assert all(d > 0 for d in delays)
    assert sum(delays) == pytest.approx(3.0 / 2.0, abs=1e-6)


def test_infinite_speed_never_sleeps():
    _, _, delays = run_replay(make_episode(), speed=float("inf"))
    assert delays == []


def test_invalid_speed_raises():
    with pytest.raises(ValueError):
        replay(make_episode(), speed=0)
    with pytest.raises(ValueError):
        replay(make_episode(), speed=-1.0)


def test_unknown_stream_raises():
    with pytest.raises(ValueError):
        replay(make_episode(), streams={"lidar"})


def test_line_format():
    _, lines, _ = run_replay(make_episode(), speed=float("inf"))
    assert lines[0] == "[  0.000 s] event  task_start"


def test_empty_episode_emits_nothing():
    empty = replace(make_episode(), joint=(), camera=(), events=(), clock=())
    count, lines, _ = run_replay(empty, speed=float("inf"))
    assert count == 0
    assert lines == []


def test_a_late_starting_stream_looks_late():
    ep = make_episode()
    shifted = tuple(replace(f, t_ns=f.t_ns + 200_000_000) for f in ep.camera)
    _, lines, _ = run_replay(
        replace(ep, camera=shifted), speed=float("inf"), streams={"camera"}, limit=1
    )
    assert lines == ["[  0.200 s] camera frame 0"]


def test_replay_filter_two_streams():
    count, lines, _ = run_replay(make_episode(), speed=float("inf"), streams={"event", "camera"})
    assert count == 97
    assert not any(" joint " in line for line in lines)