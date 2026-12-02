import math
import random

from robosync.models import ClockSample, Episode, FrameSample, JointSample, TaskEvent

NS_PER_S = 1_000_000_000
EVENT_SEQUENCE = ("reach", "grasp", "lift", "place", "release")


def _check_stream_args(duration_s: float, rate_hz: int) -> None:
    if rate_hz <= 0:
        raise ValueError("rate_hz must be positive")
    if duration_s < 0:
        raise ValueError("duration_s must be non-negative")


def _timestamp_ns(start_ns: int, i: int, rate_hz: int) -> int:
    """Time of sample i, computed from the start (no accumulated error)."""
    return start_ns + (i * NS_PER_S) // rate_hz


def simulate_joint_states(duration_s, rate_hz, start_ns, seed, n_joints=6):
    _check_stream_args(duration_s, rate_hz)
    rng = random.Random(seed)
    amplitudes = [rng.uniform(0.2, 1.0) for _ in range(n_joints)]
    freqs_hz = [rng.uniform(0.2, 1.0) for _ in range(n_joints)]
    phases = [rng.uniform(0.0, 2.0 * math.pi) for _ in range(n_joints)]
    n_samples = round(duration_s * rate_hz)
    samples = []
    for i in range(n_samples):
        t_s = i / rate_hz
        positions = tuple(
            a * math.sin(2.0 * math.pi * f * t_s + p) + rng.gauss(0.0, 0.005)
            for a, f, p in zip(amplitudes, freqs_hz, phases)
        )
        samples.append(
            JointSample(seq=i, t_ns=_timestamp_ns(start_ns, i, rate_hz), positions=positions)
        )
    return samples


def simulate_camera_frames(duration_s, rate_hz, start_ns):
    _check_stream_args(duration_s, rate_hz)
    n_frames = round(duration_s * rate_hz)
    return [
        FrameSample(seq=i, t_ns=_timestamp_ns(start_ns, i, rate_hz), frame_idx=i)
        for i in range(n_frames)
    ]


def simulate_task_events(duration_s, start_ns, seed):
    if duration_s <= 0:
        raise ValueError("duration_s must be positive")
    rng = random.Random(seed)
    fractions = sorted(rng.uniform(0.05, 0.95) for _ in EVENT_SEQUENCE)
    total_ns = round(duration_s * NS_PER_S)
    offsets_ns = [0] + [round(f * total_ns) for f in fractions] + [total_ns]
    names = ["task_start", *EVENT_SEQUENCE, "task_end"]
    return [
        TaskEvent(seq=i, t_ns=start_ns + offset, name=name)
        for i, (name, offset) in enumerate(zip(names, offsets_ns))
    ]


def simulate_clock_samples(duration_s, rate_hz, start_wall_ns, start_mono_ns=42_000_000_000):
    """Clean clock readings: both clocks advance in perfect step."""
    _check_stream_args(duration_s, rate_hz)
    n_samples = round(duration_s * rate_hz)
    samples = []
    for i in range(n_samples):
        elapsed = (i * NS_PER_S) // rate_hz
        samples.append(
            ClockSample(seq=i, wall_ns=start_wall_ns + elapsed, mono_ns=start_mono_ns + elapsed)
        )
    return samples


def simulate_episode(
    duration_s,
    start_ns,
    seed,
    joint_rate_hz=100,
    camera_rate_hz=30,
    n_joints=6,
    clock_rate_hz=1,
):
    return Episode(
        episode_id=f"synthetic-seed{seed}",
        joint=tuple(simulate_joint_states(duration_s, joint_rate_hz, start_ns, seed, n_joints)),
        camera=tuple(simulate_camera_frames(duration_s, camera_rate_hz, start_ns)),
        events=tuple(simulate_task_events(duration_s, start_ns, seed + 1)),
        clock=tuple(simulate_clock_samples(duration_s, clock_rate_hz, start_ns)),
    )