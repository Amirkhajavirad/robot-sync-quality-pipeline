import json

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from robosync.sim import simulate_episode
from robosync.storage import read_episode, write_episode

START_NS = 1_700_000_000_000_000_000


def make_episode(seed=0):
    return simulate_episode(duration_s=3.0, start_ns=START_NS, seed=seed)


def test_round_trip_equal(tmp_path):
    episode = make_episode()
    write_episode(episode, tmp_path / "ep0")
    assert read_episode(tmp_path / "ep0") == episode


def test_expected_files_created(tmp_path):
    write_episode(make_episode(), tmp_path / "ep0")
    names = {p.name for p in (tmp_path / "ep0").iterdir()}
    assert names == {
        "joint.parquet",
        "camera.parquet",
        "events.parquet",
        "clock.parquet",
        "meta.json",
    }


def test_timestamps_stored_as_int64(tmp_path):
    write_episode(make_episode(), tmp_path / "ep0")
    schema = pq.read_schema(tmp_path / "ep0" / "joint.parquet")
    assert schema.field("t_ns").type == pa.int64()


def test_missing_meta_means_incomplete(tmp_path):
    write_episode(make_episode(), tmp_path / "ep0")
    (tmp_path / "ep0" / "meta.json").unlink()
    with pytest.raises(FileNotFoundError):
        read_episode(tmp_path / "ep0")


def test_unknown_schema_version_raises(tmp_path):
    write_episode(make_episode(), tmp_path / "ep0")
    meta_path = tmp_path / "ep0" / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["schema_version"] = 99
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ValueError):
        read_episode(tmp_path / "ep0")

def test_overwrite_existing_directory(tmp_path):
    first = make_episode(seed=1)
    second = make_episode(seed=2)
    write_episode(first, tmp_path / "ep0")
    write_episode(second, tmp_path / "ep0")
    assert read_episode(tmp_path / "ep0") == second