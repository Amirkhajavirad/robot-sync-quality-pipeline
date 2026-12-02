import math
import random

from robosync.models import JointSample

NS_PER_S = 1_000_000_000


def simulate_joint_states(
    duration_s: float,
    rate_hz: int,
    start_ns: int,
    seed: int,
    n_joints: int = 6,
) -> list[JointSample]:
    """Generate a deterministic synthetic joint-state stream.

    Time is injected via start_ns (never read from the real clock),
    so the same arguments always give the same output.
    """
    if rate_hz <= 0:
        raise ValueError("rate_hz must be positive")
    if duration_s < 0:
        raise ValueError("duration_s must be non-negative")

    rng = random.Random(seed)  # private RNG: does not touch global state

    # Per-joint motion parameters, drawn once before the loop.
    amplitudes = [rng.uniform(0.2, 1.0) for _ in range(n_joints)]
    freqs_hz = [rng.uniform(0.2, 1.0) for _ in range(n_joints)]
    phases = [rng.uniform(0.0, 2.0 * math.pi) for _ in range(n_joints)]

    n_samples = round(duration_s * rate_hz)
    samples: list[JointSample] = []

    for i in range(n_samples):
        t_s = i / rate_hz
        positions = tuple(
            a * math.sin(2.0 * math.pi * f * t_s + p) + rng.gauss(0.0, 0.005)
            for a, f, p in zip(amplitudes, freqs_hz, phases)
        )
        samples.append(
            JointSample(
                seq=i,
                t_ns=start_ns + (i * NS_PER_S) // rate_hz,
                positions=positions,
            )
        )

    return samples