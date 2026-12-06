"""Load one real MCAP episode, show a summary, and round-trip it through Parquet.

Usage:  python scripts/load_real.py path/to/episode.mcap
"""
import argparse
import tempfile

from robosync.mcap_io import load_mcap
from robosync.quality import build_quality_report, format_report
from robosync.storage import read_episode, write_episode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    args = parser.parse_args()

    recording = load_mcap(args.path)
    episode = recording.episode

    print(f"episode         : {episode.episode_id}")
    print(f"joint topic     : {recording.joint_topic} ({len(episode.joint)} samples)")
    print(f"camera topic    : {recording.camera_topic} ({len(episode.camera)} frames)")
    if episode.joint:
        print(f"joints per row  : {len(episode.joint[0].positions)}")
    print(f"events          : {len(episode.events)}")
    if episode.events:
        first = episode.events[0].t_ns
        for e in episode.events:
            print(f"  {e.seq:2d}  {(e.t_ns - first) / 1e9:7.3f} s  {e.name}")
    missing = sum(1 for t in recording.camera_capture_ns if t is None)
    print(f"frames without a capture time: {missing}")

    with tempfile.TemporaryDirectory() as tmp:
        write_episode(episode, tmp)
        again = read_episode(tmp)
    print("Parquet round trip:", "identical" if again == episode else "DIFFERENT")

    print()
    print(format_report(build_quality_report(episode, joint_rate_hz=200, camera_rate_hz=30)))


if __name__ == "__main__":
    main()