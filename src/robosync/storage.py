import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from robosync.models import ClockSample, Episode, FrameSample, JointSample, TaskEvent

SCHEMA_VERSION = 2

JOINT_SCHEMA = pa.schema(
    [
        ("seq", pa.int64()),
        ("t_ns", pa.int64()),
        ("positions", pa.list_(pa.float64())),
    ]
)
CAMERA_SCHEMA = pa.schema(
    [
        ("seq", pa.int64()),
        ("t_ns", pa.int64()),
        ("frame_idx", pa.int64()),
    ]
)
EVENTS_SCHEMA = pa.schema(
    [
        ("seq", pa.int64()),
        ("t_ns", pa.int64()),
        ("name", pa.string()),
    ]
)
CLOCK_SCHEMA = pa.schema(
    [
        ("seq", pa.int64()),
        ("wall_ns", pa.int64()),
        ("mono_ns", pa.int64()),
    ]
)


def write_episode(episode: Episode, directory) -> None:
    """Write an episode as four Parquet files plus meta.json (written last)."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)

    # Remove any old marker first: while we write, the folder must look incomplete.
    meta_path = directory / "meta.json"
    meta_path.unlink(missing_ok=True)

    joint_table = pa.table(
        {
            "seq": [s.seq for s in episode.joint],
            "t_ns": [s.t_ns for s in episode.joint],
            "positions": [list(s.positions) for s in episode.joint],
        },
        schema=JOINT_SCHEMA,
    )
    camera_table = pa.table(
        {
            "seq": [f.seq for f in episode.camera],
            "t_ns": [f.t_ns for f in episode.camera],
            "frame_idx": [f.frame_idx for f in episode.camera],
        },
        schema=CAMERA_SCHEMA,
    )
    events_table = pa.table(
        {
            "seq": [e.seq for e in episode.events],
            "t_ns": [e.t_ns for e in episode.events],
            "name": [e.name for e in episode.events],
        },
        schema=EVENTS_SCHEMA,
    )
    clock_table = pa.table(
        {
            "seq": [c.seq for c in episode.clock],
            "wall_ns": [c.wall_ns for c in episode.clock],
            "mono_ns": [c.mono_ns for c in episode.clock],
        },
        schema=CLOCK_SCHEMA,
    )

    pq.write_table(joint_table, directory / "joint.parquet")
    pq.write_table(camera_table, directory / "camera.parquet")
    pq.write_table(events_table, directory / "events.parquet")
    pq.write_table(clock_table, directory / "clock.parquet")

    meta = {"schema_version": SCHEMA_VERSION, "episode_id": episode.episode_id}
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")


def read_episode(directory) -> Episode:
    """Read an episode written by write_episode."""
    directory = Path(directory)

    meta = json.loads((directory / "meta.json").read_text(encoding="utf-8"))
    if meta.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"unsupported schema_version: {meta.get('schema_version')}")

    joint_rows = pq.read_table(directory / "joint.parquet").to_pylist()
    camera_rows = pq.read_table(directory / "camera.parquet").to_pylist()
    events_rows = pq.read_table(directory / "events.parquet").to_pylist()
    clock_rows = pq.read_table(directory / "clock.parquet").to_pylist()

    return Episode(
        episode_id=meta["episode_id"],
        joint=tuple(
            JointSample(seq=r["seq"], t_ns=r["t_ns"], positions=tuple(r["positions"]))
            for r in joint_rows
        ),
        camera=tuple(
            FrameSample(seq=r["seq"], t_ns=r["t_ns"], frame_idx=r["frame_idx"])
            for r in camera_rows
        ),
        events=tuple(
            TaskEvent(seq=r["seq"], t_ns=r["t_ns"], name=r["name"]) for r in events_rows
        ),
        clock=tuple(
            ClockSample(seq=r["seq"], wall_ns=r["wall_ns"], mono_ns=r["mono_ns"])
            for r in clock_rows
        ),
    )