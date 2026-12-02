from collections.abc import Iterable, Sequence
from dataclasses import replace

from robosync.models import ClockSample, FrameSample


def drop_frames(
    frames: Sequence[FrameSample], drop_positions: Iterable[int]
) -> list[FrameSample]:
    """Simulate frames that were lost before we received them.

    drop_positions are 0-based positions in `frames` to remove. Surviving
    frames keep the camera's frame_idx and their timestamps, but our own
    receive counter `seq` is renumbered 0..n-1, because we never saw the
    missing frames and so never counted them.
    """
    drop = set(drop_positions)
    bad = [p for p in drop if p < 0 or p >= len(frames)]
    if bad:
        raise ValueError(f"drop positions out of range: {sorted(bad)}")
    kept = [f for i, f in enumerate(frames) if i not in drop]
    return [replace(f, seq=new_seq) for new_seq, f in enumerate(kept)]


def inject_clock_jump(
    samples: Sequence[ClockSample], at_position: int, offset_ns: int
) -> list[ClockSample]:
    """Step the wall clock by offset_ns, starting at samples[at_position].

    The step persists for every later sample, like an NTP correction or
    someone setting the time by hand. The monotonic clock is untouched.
    Position 0 is not allowed: a jump needs a sample before it to be seen.
    """
    if not 0 < at_position < len(samples):
        raise ValueError("at_position must be between 1 and len(samples) - 1")
    return [
        replace(s, wall_ns=s.wall_ns + offset_ns) if i >= at_position else s
        for i, s in enumerate(samples)
    ]


def inject_clock_drift(
    samples: Sequence[ClockSample], drift_ppm: float
) -> list[ClockSample]:
    """Make the wall clock run fast (positive) or slow (negative) by drift_ppm.

    Apply drift to clean samples first, then add jumps: the scaling is
    measured from the first wall reading and would also scale an earlier jump.
    """
    if not samples:
        return []
    first_wall = samples[0].wall_ns
    factor = 1 + drift_ppm / 1_000_000
    return [
        replace(s, wall_ns=first_wall + round((s.wall_ns - first_wall) * factor))
        for s in samples
    ]