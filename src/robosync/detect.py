from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from robosync.models import FrameSample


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