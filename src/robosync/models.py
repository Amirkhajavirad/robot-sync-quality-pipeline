from dataclasses import dataclass


@dataclass(frozen=True)
class JointSample:
    """One snapshot of all joint positions at a single instant."""

    seq: int
    t_ns: int
    positions: tuple[float, ...]


@dataclass(frozen=True)
class FrameSample:
    """One camera frame, described only by its counter (no pixels)."""

    seq: int          # our own capture counter
    t_ns: int         # when we received the frame
    frame_idx: int    # counter stamped by the camera itself


@dataclass(frozen=True)
class TaskEvent:
    """A named moment in the task, e.g. 'grasp'. Irregular in time."""

    seq: int
    t_ns: int
    name: str


@dataclass(frozen=True)
class ClockSample:
    """The wall clock and a monotonic clock, read at the same moment."""

    seq: int
    wall_ns: int    # wall clock: can be stepped by NTP or a person
    mono_ns: int    # monotonic clock: only moves forward, steadily


@dataclass(frozen=True)
class Episode:
    """One recording session: every stream, captured together."""

    episode_id: str
    joint: tuple[JointSample, ...]
    camera: tuple[FrameSample, ...]
    events: tuple[TaskEvent, ...]
    clock: tuple[ClockSample, ...] = ()