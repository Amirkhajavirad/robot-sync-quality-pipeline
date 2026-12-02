from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from robosync.models import ClockSample, FrameSample


@dataclass(frozen=True)
class FrameGap:
    """A run of consecutive camera frames that never arrived."""

    after_frame_idx: int   # last frame_idx seen before the gap
    missing_count: int     # how many frames are missing
    t_before_ns: int       # timestamp of the frame before the gap
    t_after_ns: int        # timestamp of the frame after the gap


@dataclass(frozen=True)
class DropReport:
    n_received: int
    n_missing: int
    gaps: tuple[FrameGap, ...]
    out_of_order: int      # neighbours where frame_idx did not increase

    @property
    def drop_ratio(self) -> float:
        total = self.n_received + self.n_missing
        return self.n_missing / total if total else 0.0


def detect_dropped_frames(frames: Sequence[FrameSample]) -> DropReport:
    """Find gaps in the camera's own frame counter."""
    gaps: list[FrameGap] = []
    out_of_order = 0

    for prev, cur in pairwise(frames):
        step = cur.frame_idx - prev.frame_idx
        if step > 1:
            gaps.append(
                FrameGap(
                    after_frame_idx=prev.frame_idx,
                    missing_count=step - 1,
                    t_before_ns=prev.t_ns,
                    t_after_ns=cur.t_ns,
                )
            )
        elif step < 1:
            out_of_order += 1

    return DropReport(
        n_received=len(frames),
        n_missing=sum(g.missing_count for g in gaps),
        gaps=tuple(gaps),
        out_of_order=out_of_order,
    )




DEFAULT_JUMP_THRESHOLD_NS = 50_000_000  # 50 ms


@dataclass(frozen=True)
class ClockJump:
    """A sudden step of the wall clock relative to the monotonic clock."""

    after_seq: int   # seq of the sample just before the jump
    size_ns: int     # positive: wall clock jumped forward; negative: backward


@dataclass(frozen=True)
class ClockReport:
    n_samples: int
    jumps: tuple[ClockJump, ...]
    drift_ppm: float   # positive: wall clock runs fast compared to monotonic


def analyze_clock(
    samples: Sequence[ClockSample],
    jump_threshold_ns: int = DEFAULT_JUMP_THRESHOLD_NS,
) -> ClockReport:
    """Compare the wall clock with the monotonic clock, sample by sample.

    Between two neighbouring samples the wall clock should advance exactly as
    much as the monotonic clock. The difference is `change`. A large change is
    a jump. Small changes are added up and give the drift rate.
    """
    jumps: list[ClockJump] = []
    small_change_ns = 0    # sum of changes that are not jumps
    small_elapsed_ns = 0   # monotonic time covered by those changes

    for prev, cur in pairwise(samples):
        d_mono = cur.mono_ns - prev.mono_ns
        if d_mono <= 0:
            raise ValueError(f"monotonic clock did not increase at seq {cur.seq}")
        change = (cur.wall_ns - prev.wall_ns) - d_mono
        if abs(change) > jump_threshold_ns:
            jumps.append(ClockJump(after_seq=prev.seq, size_ns=change))
        else:
            small_change_ns += change
            small_elapsed_ns += d_mono

    drift_ppm = (
        small_change_ns / small_elapsed_ns * 1_000_000 if small_elapsed_ns else 0.0
    )
    return ClockReport(n_samples=len(samples), jumps=tuple(jumps), drift_ppm=drift_ppm)