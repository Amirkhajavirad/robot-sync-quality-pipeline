from collections.abc import Iterable, Sequence
from dataclasses import replace

from robosync.models import FrameSample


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