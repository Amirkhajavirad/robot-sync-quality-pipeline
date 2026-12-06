import pytest

from robosync.quality import build_quality_report
from robosync.real import RawMessage, build_recording

JOINT = "/robot_left/state"
CAMERA = "/camera_global_left/image"
EVENTS = "/episode/events"


def msg(topic, log_ns, payload_ns=None, positions=(), label=""):
    return RawMessage(
        topic=topic, log_ns=log_ns, payload_ns=payload_ns, positions=positions, label=label
    )


def small_recording():
    return [
        msg(JOINT, 1_000, positions=(0.1, 0.2)),
        msg(JOINT, 6_000, positions=(0.3, 0.4)),
        msg(CAMERA, 2_000, payload_ns=900_000),
        msg(CAMERA, 35_000, payload_ns=933_000),
        msg(EVENTS, 500, label="task_start"),
        msg(EVENTS, 40_000, label="task_end"),
        msg("/tf", 3_000),  # a topic we do not load
    ]


def test_streams_are_split_by_topic_and_other_topics_are_ignored():
    ep = build_recording("ep", small_recording()).episode
    assert len(ep.joint) == 2
    assert len(ep.camera) == 2
    assert len(ep.events) == 2
    assert ep.clock == ()


def test_times_come_from_log_time_not_from_the_payload():
    ep = build_recording("ep", small_recording()).episode
    assert [f.t_ns for f in ep.camera] == [2_000, 35_000]


def test_seq_and_frame_idx_count_in_arrival_order():
    ep = build_recording("ep", small_recording()).episode
    assert [s.seq for s in ep.joint] == [0, 1]
    assert [f.seq for f in ep.camera] == [0, 1]
    assert [f.frame_idx for f in ep.camera] == [0, 1]


def test_camera_capture_times_stay_in_step_with_the_frames():
    rec = build_recording("ep", small_recording())
    assert rec.camera_capture_ns == (900_000, 933_000)
    assert len(rec.camera_capture_ns) == len(rec.episode.camera)


def test_missing_capture_time_is_kept_as_none():
    messages = [
        msg(JOINT, 1),
        msg(CAMERA, 2, payload_ns=None),
        msg(CAMERA, 3, payload_ns=70),
    ]
    rec = build_recording("ep", messages)
    assert rec.camera_capture_ns == (None, 70)


def test_joint_positions_are_kept():
    ep = build_recording("ep", small_recording()).episode
    assert ep.joint[0].positions == (0.1, 0.2)
    assert ep.joint[1].positions == (0.3, 0.4)


def test_event_names_use_the_label_or_a_numbered_fallback():
    messages = [
        msg(JOINT, 1),
        msg(CAMERA, 2),
        msg(EVENTS, 10, label="grasp"),
        msg(EVENTS, 20),
    ]
    ep = build_recording("ep", messages).episode
    assert [e.name for e in ep.events] == ["grasp", "event_1"]


def test_missing_events_topic_gives_an_episode_without_events():
    ep = build_recording("ep", [msg(JOINT, 1), msg(CAMERA, 2)]).episode
    assert ep.events == ()


def test_missing_joint_topic_lists_the_available_topics():
    with pytest.raises(ValueError, match="available topics"):
        build_recording("ep", [msg(CAMERA, 2), msg(EVENTS, 3)])


def test_other_topics_can_be_chosen():
    messages = [msg("/robot_right/state", 1), msg("/camera_wrist_left/image", 2)]
    rec = build_recording(
        "ep",
        messages,
        joint_topic="/robot_right/state",
        camera_topic="/camera_wrist_left/image",
    )
    assert rec.joint_topic == "/robot_right/state"
    assert len(rec.episode.joint) == 1
    assert len(rec.episode.camera) == 1


def test_same_log_time_keeps_the_original_order():
    messages = [
        msg(JOINT, 5, positions=(1.0,)),
        msg(JOINT, 5, positions=(2.0,)),
        msg(CAMERA, 1),
    ]
    ep = build_recording("ep", messages).episode
    assert [s.positions for s in ep.joint] == [(1.0,), (2.0,)]


def test_a_clean_loaded_episode_passes_the_existing_quality_checks():
    # 10 s window: 200 Hz joints, 30 Hz camera. Only the missing clock should be reported.
    start = 1_000_000_000
    messages = [msg(EVENTS, start, label="task_start"), msg(EVENTS, start + 10_000_000_000)]
    messages += [msg(JOINT, start + i * 5_000_000) for i in range(2000)]
    messages += [msg(CAMERA, start + round(i * 1e9 / 30)) for i in range(300)]
    ep = build_recording("ep", messages).episode
    report = build_quality_report(ep, joint_rate_hz=200, camera_rate_hz=30)
    assert report.issues == ("clock: no readings recorded",)


def test_frame_counter_gaps_cannot_see_drops_in_loaded_data():
    # Documents the limitation: frame_idx is our own counter, so it has no gaps.
    start = 0
    messages = [msg(EVENTS, start), msg(EVENTS, 1_000_000_000), msg(JOINT, start)]
    messages += [msg(CAMERA, start + i * 33_333_333) for i in range(30) if i not in (10, 11)]
    report = build_quality_report(build_recording("ep", messages).episode)
    assert report.drops.gaps == ()


def test_messages_that_arrive_out_of_order_are_sorted_by_log_time():
    messages = [
        RawMessage("/robot_left/state", 30, positions=(3.0,)),
        RawMessage("/robot_left/state", 10, positions=(1.0,)),
        RawMessage("/robot_left/state", 20, positions=(2.0,)),
        RawMessage("/camera_global_left/image", 5),
    ]
    ep = build_recording("ep", messages).episode
    assert [s.t_ns for s in ep.joint] == [10, 20, 30]
    assert [s.seq for s in ep.joint] == [0, 1, 2]
    assert [s.positions for s in ep.joint] == [(1.0,), (2.0,), (3.0,)]