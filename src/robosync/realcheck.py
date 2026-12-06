"""Timing checks for real recordings.

Real data breaks two assumptions the synthetic checks made: the nominal rate is
not exact, and the span between the first and last event is not the span of the
streams. Everything here is measured from the timestamps themselves.
"""

from dataclasses import dataclass
from itertools import pairwise
from math import sqrt
from statistics import median

from robosync.quality import DEFAULT_MAX_DRIFT_PPM
from robosync.real import RealRecording

NS_PER_S = 1_000_000_000
GAP_FACTOR = 1.5       # a gap longer than 1.5 typical gaps may hold missing messages
STALL_FACTOR = 10.0    # a gap longer than 10 typical gaps is reported as a stall
RATE_TOLERANCE = 0.05  # measured rate may differ from the nominal rate by 5%
MIN_DRIFT_SPAN_S = 60.0  # shorter recordings are never judged for drift


@dataclass(frozen=True)
class Gap:
    after_seq: int   # index of the message before the gap
    gap_ns: int
    n_missing: int   # how many messages the gap could hold


@dataclass(frozen=True)
class StreamTiming:
    n: int
    span_s: float
    rate_hz: float
    median_gap_ns: int
    max_gap_ns: int
    gaps: tuple[Gap, ...]

    @property
    def n_missing(self) -> int:
        return sum(g.n_missing for g in self.gaps)


@dataclass(frozen=True)
class OffsetFit:
    """How far the camera's own clock is from the recording timeline, and how it moves."""

    n: int
    median_ns: int       # capture time minus log_time
    jitter_ns: int       # largest offset minus smallest offset
    drift_ppm: float     # positive: the camera clock runs faster than the timeline
    drift_se_ppm: float  # standard error of the drift estimate


@dataclass(frozen=True)
class RealReport:
    episode_id: str
    span_s: float
    joint: StreamTiming
    camera_arrival: StreamTiming
    camera_capture: StreamTiming | None
    offset: OffsetFit | None
    drift_judged: bool       # False when the recording is too short to judge drift
    issues: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.issues


def analyze_timing(times_ns, gap_factor: float = GAP_FACTOR) -> StreamTiming:
    """Measure the rate and find gaps, using the typical (median) gap as the period."""
    times = sorted(times_ns)
    if len(times) < 3:
        raise ValueError("need at least 3 timestamps to measure timing")
    gaps_ns = [b - a for a, b in pairwise(times)]
    typical = median(gaps_ns)
    if typical <= 0:
        raise ValueError("timestamps do not advance")

    gaps = []
    for i, gap in enumerate(gaps_ns):
        if gap > gap_factor * typical:
            n_missing = round(gap / typical) - 1
            if n_missing > 0:
                gaps.append(Gap(after_seq=i, gap_ns=gap, n_missing=n_missing))

    span_s = (times[-1] - times[0]) / NS_PER_S
    return StreamTiming(
        n=len(times),
        span_s=span_s,
        rate_hz=(len(times) - 1) / span_s,
        median_gap_ns=round(typical),
        max_gap_ns=max(gaps_ns),
        gaps=tuple(gaps),
    )


def fit_offset(log_ns, capture_ns) -> OffsetFit:
    """Fit capture - log_time against log_time with a straight line.

    The slope is the drift between the two clocks. Its standard error says how
    much to trust it: short and jittery recordings cannot prove a small drift.
    """
    pairs = [(log, cap) for log, cap in zip(log_ns, capture_ns) if cap is not None]
    if len(pairs) < 3:
        raise ValueError("need at least 3 frames with a capture time")

    start = pairs[0][0]
    xs = [(log - start) / NS_PER_S for log, _ in pairs]
    offsets = [cap - log for log, cap in pairs]
    base = median(offsets)
    ys = [o - base for o in offsets]

    n = len(pairs)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    sxx = sum((x - mean_x) ** 2 for x in xs)
    if sxx == 0:
        raise ValueError("log times do not advance")
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / sxx  # ns per s
    residual = sum((y - mean_y - slope * (x - mean_x)) ** 2 for x, y in zip(xs, ys))
    slope_se = sqrt(residual / (n - 2) / sxx)

    # 1 ppm is 1000 ns of error per second.
    return OffsetFit(
        n=n,
        median_ns=round(base),
        jitter_ns=max(offsets) - min(offsets),
        drift_ppm=slope / 1000,
        drift_se_ppm=slope_se / 1000,
    )


def _check_rate(issues, name, measured_hz, nominal_hz, tolerance) -> None:
    if nominal_hz is None:
        return
    if abs(measured_hz - nominal_hz) / nominal_hz > tolerance:
        issues.append(
            f"{name}: measured rate {measured_hz:.1f} Hz differs from the nominal "
            f"{nominal_hz:g} Hz by more than {tolerance:.0%}"
        )


def build_real_report(
    recording: RealRecording,
    joint_rate_hz: float | None = None,
    camera_rate_hz: float | None = None,
    rate_tolerance: float = RATE_TOLERANCE,
    stall_factor: float = STALL_FACTOR,
    max_drift_ppm: float = DEFAULT_MAX_DRIFT_PPM,
    min_drift_span_s: float = MIN_DRIFT_SPAN_S,
) -> RealReport:
    """Check one loaded real episode and collect the problems as readable issues."""
    episode = recording.episode
    issues: list[str] = []

    joint_times = [s.t_ns for s in episode.joint]
    camera_times = [f.t_ns for f in episode.camera]
    joint = analyze_timing(joint_times)
    camera_arrival = analyze_timing(camera_times)

    # Joint: no capture time of its own, so look for stalls and a wrong rate, not lost samples.
    for gap in joint.gaps:
        if gap.gap_ns > stall_factor * joint.median_gap_ns:
            issues.append(f"joint: stall of {gap.gap_ns / 1e6:.1f} ms after sample {gap.after_seq}")
    _check_rate(issues, "joint", joint.rate_hz, joint_rate_hz, rate_tolerance)

    # Camera: judge lost frames by capture time. Arrival time also contains transport jitter.
    n_no_capture = sum(1 for t in recording.camera_capture_ns if t is None)
    camera_capture = None
    offset = None
    drift_judged = False
    if n_no_capture == 0:
        camera_capture = analyze_timing(list(recording.camera_capture_ns))
        if camera_capture.n_missing:
            issues.append(
                f"camera: {camera_capture.n_missing} frame(s) missing in "
                f"{len(camera_capture.gaps)} gap(s) (capture timestamps)"
            )
        offset = fit_offset(camera_times, recording.camera_capture_ns)
        # The error bar assumes independent noise; real latency noise comes in bursts,
        # so short recordings are not judged at all.
        drift_judged = camera_arrival.span_s >= min_drift_span_s
        if drift_judged and abs(offset.drift_ppm) - 2 * offset.drift_se_ppm > max_drift_ppm:
            issues.append(
                f"camera clock: drift {offset.drift_ppm:+.1f} +/- {offset.drift_se_ppm:.1f} ppm "
                f"exceeds the {max_drift_ppm:.0f} ppm limit"
            )
    elif n_no_capture < len(episode.camera):
        issues.append(f"camera: {n_no_capture} frame(s) have no capture timestamp")
    _check_rate(
        issues, "camera", (camera_capture or camera_arrival).rate_hz, camera_rate_hz, rate_tolerance
    )

    starts = [joint_times[0], camera_times[0]]
    ends = [joint_times[-1], camera_times[-1]]
    return RealReport(
        episode_id=episode.episode_id,
        span_s=(max(ends) - min(starts)) / NS_PER_S,
        joint=joint,
        camera_arrival=camera_arrival,
        camera_capture=camera_capture,
        offset=offset,
        drift_judged=drift_judged,
        issues=tuple(issues),
    )


def _timing_line(label: str, t: StreamTiming, count_missing: bool) -> str:
    line = (
        f"{label}: {t.n} messages, {t.rate_hz:.1f} Hz, median gap {t.median_gap_ns / 1e6:.2f} ms, "
        f"max gap {t.max_gap_ns / 1e6:.2f} ms ({t.max_gap_ns / t.median_gap_ns:.1f}x)"
    )
    if count_missing:
        return line + f", gaps that could hold {t.n_missing} message(s)"
    # Without an independent capture time, counting gaps over-counts bursty stamps.
    stalls = sum(1 for g in t.gaps if g.gap_ns > STALL_FACTOR * t.median_gap_ns)
    return line + f", stalls (over {STALL_FACTOR:g}x the median gap): {stalls}"


def format_real_report(report: RealReport) -> str:
    """Turn a RealReport into plain text for a person to read."""
    verdict = "OK" if report.ok else f"ISSUES FOUND ({len(report.issues)})"
    lines = [
        f"Real recording report: {report.episode_id}",
        f"Span: {report.span_s:.2f} s",
        f"Verdict: {verdict}",
        "",
        _timing_line("Joint", report.joint, count_missing=False),
        _timing_line("Camera by arrival time", report.camera_arrival, count_missing=True),
    ]
    if report.camera_capture is not None:
        lines.append(_timing_line("Camera by capture time", report.camera_capture, count_missing=True))
        for gap in report.camera_capture.gaps[:5]:
            lines.append(
                f"  capture gap after frame {gap.after_seq}: "
                f"{gap.gap_ns / 1e6:.1f} ms ({gap.n_missing} missing)"
            )
    else:
        lines.append("Camera by capture time: not available")
    if report.offset is not None:
        o = report.offset
        note = "" if report.drift_judged else f" (under {MIN_DRIFT_SPAN_S:g} s: drift not judged)"
        lines.append(
            f"Camera clock offset (capture - log_time): median {o.median_ns / 1e6:,.1f} ms, "
            f"jitter {o.jitter_ns / 1e6:.1f} ms, drift {o.drift_ppm:+.1f} +/- {o.drift_se_ppm:.1f} ppm{note}"
        )
    if report.issues:
        lines += ["", "Issues:"] + [f"  - {issue}" for issue in report.issues]
    return "\n".join(lines)