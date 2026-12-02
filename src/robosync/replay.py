import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from heapq import merge

from robosync.models import Episode

STREAM_NAMES = ("event", "camera", "joint")


@dataclass(frozen=True)
class ReplayItem:
    t_ns: int
    stream: str   # "event", "camera" or "joint"
    label: str


def iter_timeline(episode: Episode) -> Iterator[ReplayItem]:
    """All streams merged into one sequence ordered by time (clock readings excluded)."""
    events = (ReplayItem(e.t_ns, "event", e.name) for e in episode.events)
    camera = (ReplayItem(f.t_ns, "camera", f"frame {f.frame_idx}") for f in episode.camera)
    joint = (
        ReplayItem(
            s.t_ns,
            "joint",
            f"seq {s.seq}  j0={s.positions[0]:+.3f}" if s.positions else f"seq {s.seq}",
        )
        for s in episode.joint
    )
    # When timestamps tie, merge keeps this order: events first, then camera, then joint.
    return merge(events, camera, joint, key=lambda item: item.t_ns)


def _print_now(line: str) -> None:
    print(line, flush=True)


def replay(
    episode: Episode,
    speed: float = 1.0,
    streams: Iterable[str] | None = None,
    limit: int | None = None,
    emit: Callable[[str], None] = _print_now,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Play an episode back in time order, pausing between items like the original.

    speed=2.0 plays twice as fast; speed=float("inf") does not pause at all.
    `emit` and `sleep` can be replaced, so tests never have to wait.
    Returns how many lines were emitted.
    """
    if speed <= 0:
        raise ValueError("speed must be positive")
    if limit is not None and limit < 0:
        raise ValueError("limit must not be negative")
    wanted = set(STREAM_NAMES if streams is None else streams)
    unknown = wanted - set(STREAM_NAMES)
    if unknown:
        raise ValueError(
            f"unknown stream(s) {sorted(unknown)}; choose from {list(STREAM_NAMES)}"
        )

    # Times are shown relative to the start of the whole episode, even when
    # some streams are filtered out, so a stream that starts late looks late.
    first = next(iter_timeline(episode), None)
    if first is None:
        return 0
    start_ns = first.t_ns

    emitted = 0
    prev_ns = None
    for item in iter_timeline(episode):
        if item.stream not in wanted:
            continue
        if limit is not None and emitted >= limit:
            break
        if prev_ns is not None:
            delay_s = (item.t_ns - prev_ns) / 1e9 / speed
            if delay_s > 0:
                sleep(delay_s)
        prev_ns = item.t_ns
        emit(f"[{(item.t_ns - start_ns) / 1e9:7.3f} s] {item.stream:<6} {item.label}")
        emitted += 1
    return emitted