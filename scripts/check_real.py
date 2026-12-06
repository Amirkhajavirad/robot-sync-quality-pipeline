"""Check one or more real MCAP episodes and print a report for each, then a summary.

Usage:  python scripts/check_real.py data/real/a.mcap data/real/b.mcap
        python scripts/check_real.py data/real/a.mcap --camera-topic /camera_wrist_left/image
"""
import argparse
from pathlib import Path

from robosync.mcap_io import load_mcap
from robosync.real import DEFAULT_CAMERA_TOPIC, DEFAULT_JOINT_TOPIC
from robosync.realcheck import build_real_report, format_real_report


def summary_row(name, report):
    capture = report.camera_capture
    missing_capture = "-" if capture is None else str(capture.n_missing)
    if report.offset is None:
        jitter, drift = "-", "-"
    else:
        jitter = f"{report.offset.jitter_ns / 1e6:.1f}"
        drift = f"{report.offset.drift_ppm:+.0f}+/-{report.offset.drift_se_ppm:.0f}"
        if not report.drift_judged:
            drift += " n/j"
    return (
        f"{name:<32} {report.span_s:>6.2f} {report.joint.rate_hz:>8.1f} "
        f"{report.camera_arrival.rate_hz:>7.1f} {report.camera_arrival.n_missing:>9} "
        f"{missing_capture:>9} {jitter:>10} {drift:>18} {len(report.issues):>6}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+")
    parser.add_argument("--joint-topic", default=DEFAULT_JOINT_TOPIC)
    parser.add_argument("--camera-topic", default=DEFAULT_CAMERA_TOPIC)
    parser.add_argument("--joint-hz", type=float, default=200.0)
    parser.add_argument("--camera-hz", type=float, default=30.0)
    args = parser.parse_args()

    rows = []
    any_issue = False
    for path in args.paths:
        name = Path(path).stem[:32]
        try:
            recording = load_mcap(
                path, joint_topic=args.joint_topic, camera_topic=args.camera_topic
            )
            report = build_real_report(
                recording, joint_rate_hz=args.joint_hz, camera_rate_hz=args.camera_hz
            )
        except ValueError as error:
            print(f"{name}: error: {error}\n")
            any_issue = True
            continue
        print(format_real_report(report))
        print()
        rows.append(summary_row(name, report))
        any_issue = any_issue or not report.ok

    print(
        f"{'episode':<32} {'span s':>6} {'joint Hz':>8} {'cam Hz':>7} "
        f"{'miss arr.':>9} {'miss cap.':>9} {'jitter ms':>10} {'drift ppm':>18} {'issues':>6}"
    )
    for row in rows:
        print(row)
    return 1 if any_issue else 0


if __name__ == "__main__":
    raise SystemExit(main())