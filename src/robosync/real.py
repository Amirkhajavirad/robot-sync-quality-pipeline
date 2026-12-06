"""Turn raw messages from a real recording into an Episode.

This module never opens a file. It receives plain RawMessage objects, so it can
be tested without MCAP files and without any extra libraries.
"""

from dataclasses import dataclass

from robosync.models import Episode, FrameSample, JointSample, TaskEvent

DEFAULT_JOINT_TOPIC = "/robot_left/state"
DEFAULT_CAMERA_TOPIC = "/camera_global_left/image"
DEFAULT_EVENTS_TOPIC = "/episode/events"


@dataclass(frozen=True)
class RawMessage:
    """One message from a recording, reduced to what we need."""

    topic: str
    log_ns: int                      # the recorder's timeline (shared by all topics)
    payload_ns: int | None = None    # the message's own timestamp, if it has one
    positions: tuple[float, ...] = ()
    label: str = ""


@dataclass(frozen=True)
class RealRecording:
    """An Episode plus the extra timing information real cameras give us."""

    episode: Episode
    camera_capture_ns: tuple[int | None, ...]   # one entry per frame in episode.camera
    joint_topic: str
    camera_topic: str


def _group_by_topic(messages) -> dict[str, list[RawMessage]]:
    by_topic: dict[str, list[RawMessage]] = {}
    for message in messages:
        by_topic.setdefault(message.topic, []).append(message)
    return by_topic


def _require(by_topic: dict[str, list[RawMessage]], topic: str) -> list[RawMessage]:
    if topic not in by_topic:
        available = ", ".join(sorted(by_topic)) or "(none)"
        raise ValueError(f"topic {topic!r} not found; available topics: {available}")
    return by_topic[topic]


def _in_time_order(messages: list[RawMessage]) -> list[RawMessage]:
    # sorted() is stable: messages with the same log_ns keep their original order.
    return sorted(messages, key=lambda m: m.log_ns)


def build_recording(
    episode_id: str,
    messages,
    joint_topic: str = DEFAULT_JOINT_TOPIC,
    camera_topic: str = DEFAULT_CAMERA_TOPIC,
    events_topic: str = DEFAULT_EVENTS_TOPIC,
) -> RealRecording:
    """Build an Episode from raw messages.

    Every stream is placed on the recorder's timeline (log_ns) and numbered in
    arrival order. The real camera has no frame counter, so frame_idx is just
    that arrival number: counter-based drop detection cannot find anything here.
    A missing events topic gives an episode with no events; a missing joint or
    camera topic is an error.
    """
    by_topic = _group_by_topic(messages)

    joint_msgs = _in_time_order(_require(by_topic, joint_topic))
    camera_msgs = _in_time_order(_require(by_topic, camera_topic))
    event_msgs = _in_time_order(by_topic.get(events_topic, []))

    episode = Episode(
        episode_id=episode_id,
        joint=tuple(
            JointSample(seq=i, t_ns=m.log_ns, positions=m.positions)
            for i, m in enumerate(joint_msgs)
        ),
        camera=tuple(
            FrameSample(seq=i, t_ns=m.log_ns, frame_idx=i)
            for i, m in enumerate(camera_msgs)
        ),
        events=tuple(
            TaskEvent(seq=i, t_ns=m.log_ns, name=m.label or f"event_{i}")
            for i, m in enumerate(event_msgs)
        ),
    )
    return RealRecording(
        episode=episode,
        camera_capture_ns=tuple(m.payload_ns for m in camera_msgs),
        joint_topic=joint_topic,
        camera_topic=camera_topic,
    )