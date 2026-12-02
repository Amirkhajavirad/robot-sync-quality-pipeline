from dataclasses import dataclass


@dataclass(frozen=True)
class JointSample:
    """One snapshot of all joint positions at a single instant."""

    seq: int                       # sample counter: 0, 1, 2, ...
    t_ns: int                      # timestamp in nanoseconds (int, not float!)
    positions: tuple[float, ...]   # one angle per joint, in radians