from dataclasses import dataclass
from itertools import pairwise

from robosync.detect import (
    ClockReport,
    DropReport,
    analyze_clock,
    detect_dropped_frames,
)
from robosync.models import Episode

DEFAULT_MAX_DRIFT_PPM = 100.0
DEFAULT_START_SKEW_TOLERANCE_NS = 50_000_000  # 50 ms


@dataclass(frozen=True)
class StreamStats:
    name: str
    n_expected: int | None   # None when we cannot know (e.g. irregular events)
    n_received: int
    first_t_ns: int | None
    last_t_ns: int | None


@dataclass(frozen=True)
class QualityReport:
    episode_id: str
    duration_s: float
    streams: tuple[StreamStats, ...]
    drops: DropReport
    clock: ClockReport
    start_skew_ns: int
    events_in_order: bool
    issues: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.issues


def _episode_duration_s(episode: Episode) -> float:
    """The episode window is the time from the first to the last task event."""
    if len(episode.events) < 2:
        return 0.0
    return (episode.events[-1].t_ns - episode.events[0].t_ns) / 1e9


def _stats(name: str, times: list[int], n_expected: int | None) -> StreamStats:
    return StreamStats(
        name=name,
        n_expected=n_expected,
        n_received=len(times),
        first_t_ns=times[0] if times else None,
        last_t_ns=times[-1] if times else None,
    )


def build_quality_report(
    episode: Episode,
    joint_rate_hz: int = 100,
    camera_rate_hz: int = 30,
    clock_rate_hz: int = 1,
    max_drift_ppm: float = DEFAULT_MAX_DRIFT_PPM,
    start_skew_tolerance_ns: int = DEFAULT_START_SKEW_TOLERANCE_NS,
) -> QualityReport:
    """Run every check on one episode and collect the problems as readable issues."""
    issues: list[str] = []

    duration_s = _episode_duration_s(episode)
    window_known = duration_s > 0
    if not window_known:
        issues.append("events: need task_start and task_end to know the episode window")

    def expected(rate_hz: int) -> int | None:
        return round(duration_s * rate_hz) if window_known else None

    joint_times = [s.t_ns for s in episode.joint]
    camera_times = [f.t_ns for f in episode.camera]
    event_times = [e.t_ns for e in episode.events]
    clock_times = [c.wall_ns for c in episode.clock]

    joint_stats = _stats("joint", joint_times, expected(joint_rate_hz))
    camera_stats = _stats("camera", camera_times, expected(camera_rate_hz))
    event_stats = _stats("events", event_times, None)
    clock_stats = _stats("clock", clock_times, expected(clock_rate_hz))

    # Joint: compare the number of samples with what the rate and duration promise.
    if joint_stats.n_expected is not None and joint_stats.n_received != joint_stats.n_expected:
        issues.append(
            f"joint: expected {joint_stats.n_expected} samples, got {joint_stats.n_received}"
        )

    # Camera: gaps in the counter, plus drops at the start or end that gaps cannot show.
    drops = detect_dropped_frames(episode.camera)
    if drops.gaps:
        issues.append(
            f"camera: {drops.n_missing} frame(s) missing in {len(drops.gaps)} gap(s)"
        )
    if drops.out_of_order:
        issues.append(f"camera: {drops.out_of_order} out-of-order frame counter(s)")
    if camera_stats.n_expected is not None:
        unexplained = camera_stats.n_expected - (drops.n_received + drops.n_missing)
        if unexplained > 0:
            issues.append(f"camera: {unexplained} frame(s) missing at the start or end")
        elif unexplained < 0:
            issues.append(f"camera: {-unexplained} more frame(s) than expected")

    # Clock: jumps and drift, or a clear message if the reference clock is broken.
    try:
        clock = analyze_clock(episode.clock)
    except ValueError:
        clock = ClockReport(n_samples=len(episode.clock), jumps=(), drift_ppm=0.0)
        issues.append("clock: monotonic clock went backwards; clock analysis is not possible")
    for jump in clock.jumps:
        issues.append(
            f"clock: wall clock jumped {jump.size_ns / 1e6:+.0f} ms after reading {jump.after_seq}"
        )
    if abs(clock.drift_ppm) > max_drift_ppm:
        issues.append(
            f"clock: drift {clock.drift_ppm:+.1f} ppm exceeds the {max_drift_ppm:.0f} ppm limit"
        )
    if not episode.clock:
        issues.append("clock: no readings recorded")
    elif clock_stats.n_expected is not None and clock_stats.n_received != clock_stats.n_expected:
        issues.append(
            f"clock: expected {clock_stats.n_expected} readings, got {clock_stats.n_received}"
        )

    # Events: timestamps must not go backwards.
    events_in_order = all(b.t_ns >= a.t_ns for a, b in pairwise(episode.events))
    if not events_in_order:
        issues.append("events: timestamps are not in order")

    # Start skew: all streams should begin at about the same time.
    starts = [t[0] for t in (joint_times, camera_times, event_times) if t]
    start_skew_ns = max(starts) - min(starts) if len(starts) >= 2 else 0
    if start_skew_ns > start_skew_tolerance_ns:
        issues.append(f"streams start {start_skew_ns / 1e6:.1f} ms apart")

    return QualityReport(
        episode_id=episode.episode_id,
        duration_s=duration_s,
        streams=(joint_stats, camera_stats, event_stats, clock_stats),
        drops=drops,
        clock=clock,
        start_skew_ns=start_skew_ns,
        events_in_order=events_in_order,
        issues=tuple(issues),
    )


def format_report(report: QualityReport) -> str:
    """Turn a QualityReport into plain text for a person to read."""
    verdict = "OK" if report.ok else f"ISSUES FOUND ({len(report.issues)})"
    lines = [
        f"Quality report: {report.episode_id}",
        f"Duration: {report.duration_s:.2f} s",
        f"Verdict: {verdict}",
        "",
        "Streams:",
    ]
    for s in report.streams:
        expected = f", {s.n_expected} expected" if s.n_expected is not None else ""
        lines.append(f"  {s.name}: {s.n_received} received{expected}")
    lines += [
        "",
        f"Camera drops: {report.drops.n_missing} missing "
        f"({report.drops.drop_ratio:.1%}), {len(report.drops.gaps)} gap(s)",
        f"Clock: {len(report.clock.jumps)} jump(s), drift {report.clock.drift_ppm:+.1f} ppm",
        f"Start skew between streams: {report.start_skew_ns / 1e6:.1f} ms",
    ]
    if report.issues:
        lines += ["", "Issues:"] + [f"  - {issue}" for issue in report.issues]
    return "\n".join(lines)