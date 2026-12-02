import argparse
import json
import sys
from dataclasses import asdict, replace
from pathlib import Path

from robosync.faults import drop_frames, inject_clock_drift, inject_clock_jump
from robosync.models import Episode
from robosync.quality import DEFAULT_MAX_DRIFT_PPM, build_quality_report, format_report
from robosync.replay import replay
from robosync.sim import simulate_episode
from robosync.storage import read_episode, write_episode

DEFAULT_START_NS = 1_700_000_000_000_000_000


def _parse_positions(text: str) -> list[int]:
    return [int(part) for part in text.split(",") if part.strip()]


def _parse_streams(text: str) -> set[str]:
    return {part.strip() for part in text.split(",") if part.strip()}


def _load_episode(path: str) -> Episode:
    try:
        return read_episode(path)
    except FileNotFoundError as exc:
        missing = Path(exc.filename).name if exc.filename else "a file"
        raise ValueError(f"no complete episode at {path} (missing {missing})") from exc


def _apply_faults(
    episode: Episode,
    drop_positions: list[int],
    drift_ppm: float,
    jump_at: int | None,
    jump_ms: float,
) -> Episode:
    if jump_at is None and jump_ms != 0:
        raise ValueError("--clock-jump-ms needs --clock-jump-at")
    camera = tuple(drop_frames(episode.camera, drop_positions)) if drop_positions else episode.camera
    clock = episode.clock
    if drift_ppm:
        clock = tuple(inject_clock_drift(clock, drift_ppm))   # drift first, then jumps
    if jump_at is not None:
        clock = tuple(inject_clock_jump(clock, jump_at, round(jump_ms * 1_000_000)))
    return replace(episode, camera=camera, clock=clock)


def cmd_generate(args) -> int:
    episode = simulate_episode(
        duration_s=args.duration, start_ns=DEFAULT_START_NS, seed=args.seed
    )
    episode = _apply_faults(
        episode, args.drop_frames, args.clock_drift_ppm, args.clock_jump_at, args.clock_jump_ms
    )
    write_episode(episode, args.out)
    print(f"wrote {args.out} ({episode.episode_id}, {args.duration:g} s)")
    return 0


def cmd_report(args) -> int:
    episode = _load_episode(args.path)
    report = build_quality_report(
        episode,
        joint_rate_hz=args.joint_hz,
        camera_rate_hz=args.camera_hz,
        clock_rate_hz=args.clock_hz,
        max_drift_ppm=args.max_drift_ppm,
    )
    if args.json:
        print(json.dumps({"ok": report.ok, **asdict(report)}, indent=2))
    else:
        print(format_report(report))
    return 0 if report.ok else 1


def cmd_replay(args) -> int:
    episode = _load_episode(args.path)
    replay(episode, speed=args.speed, streams=args.streams, limit=args.limit)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="robosync",
        description="Generate, check and replay synthetic robot recordings.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="create a synthetic episode folder")
    gen.add_argument("out", help="folder to write the episode to")
    gen.add_argument("--duration", type=float, default=10.0, help="seconds (default 10)")
    gen.add_argument("--seed", type=int, default=0)
    gen.add_argument(
        "--drop-frames",
        type=_parse_positions,
        default=[],
        metavar="POSITIONS",
        help='camera frame positions to drop, comma separated, e.g. "100,101,102"',
    )
    gen.add_argument("--clock-drift-ppm", type=float, default=0.0)
    gen.add_argument("--clock-jump-at", type=int, default=None, metavar="POSITION")
    gen.add_argument("--clock-jump-ms", type=float, default=0.0, metavar="MS")
    gen.set_defaults(func=cmd_generate)

    rep = sub.add_parser("report", help="print the quality report of an episode folder")
    rep.add_argument("path")
    rep.add_argument("--json", action="store_true", help="print JSON instead of text")
    rep.add_argument("--joint-hz", type=int, default=100)
    rep.add_argument("--camera-hz", type=int, default=30)
    rep.add_argument("--clock-hz", type=int, default=1)
    rep.add_argument("--max-drift-ppm", type=float, default=DEFAULT_MAX_DRIFT_PPM)
    rep.set_defaults(func=cmd_report)

    play = sub.add_parser("replay", help="play an episode back in time order")
    play.add_argument("path")
    play.add_argument("--speed", type=float, default=1.0, help='2 = twice as fast, "inf" = no pauses')
    play.add_argument(
        "--streams",
        type=_parse_streams,
        default=None,
        help="comma separated: event,camera,joint (default: all)",
    )
    play.add_argument("--limit", type=int, default=None, help="stop after this many lines")
    play.set_defaults(func=cmd_replay)

    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())