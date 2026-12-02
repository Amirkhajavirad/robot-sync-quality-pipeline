import json
import subprocess
import sys

from robosync.cli import main


def make_episode_folder(tmp_path, *extra_args):
    out = tmp_path / "ep"
    code = main(["generate", str(out), "--duration", "5", *extra_args])
    assert code == 0
    return out


def test_generate_writes_an_episode(tmp_path, capsys):
    out = make_episode_folder(tmp_path)
    assert (out / "meta.json").exists()
    assert "wrote" in capsys.readouterr().out


def test_report_on_a_clean_episode_is_ok(tmp_path, capsys):
    out = make_episode_folder(tmp_path)
    capsys.readouterr()
    code = main(["report", str(out)])
    assert code == 0
    assert "Verdict: OK" in capsys.readouterr().out


def test_report_finds_the_faults_that_generate_injected(tmp_path, capsys):
    out = make_episode_folder(
        tmp_path,
        "--drop-frames", "20,21,22",
        "--clock-jump-at", "2",
        "--clock-jump-ms=-1500",
    )
    capsys.readouterr()
    code = main(["report", str(out)])
    text = capsys.readouterr().out
    assert code == 1
    assert "camera: 3 frame(s) missing in 1 gap(s)" in text
    assert "clock: wall clock jumped -1500 ms after reading 1" in text


def test_report_json_output(tmp_path, capsys):
    out = make_episode_folder(tmp_path, "--drop-frames", "20,21,22")
    capsys.readouterr()
    code = main(["report", str(out), "--json"])
    data = json.loads(capsys.readouterr().out)
    assert code == 1
    assert data["ok"] is False
    assert data["issues"] == ["camera: 3 frame(s) missing in 1 gap(s)"]


def test_replay_prints_one_line_per_event(tmp_path, capsys):
    out = make_episode_folder(tmp_path)
    capsys.readouterr()
    code = main(["replay", str(out), "--speed", "inf", "--streams", "event"])
    lines = capsys.readouterr().out.strip().splitlines()
    assert code == 0
    assert len(lines) == 7
    assert all(line.startswith("[") for line in lines)


def test_replay_limit(tmp_path, capsys):
    out = make_episode_folder(tmp_path)
    capsys.readouterr()
    main(["replay", str(out), "--speed", "inf", "--limit", "3"])
    assert len(capsys.readouterr().out.strip().splitlines()) == 3


def test_missing_folder_gives_a_clear_error(tmp_path, capsys):
    code = main(["report", str(tmp_path / "nope")])
    assert code == 2
    assert "no complete episode" in capsys.readouterr().err


def test_bad_drop_position_is_an_error_and_writes_nothing(tmp_path, capsys):
    out = tmp_path / "x"
    code = main(["generate", str(out), "--duration", "5", "--drop-frames", "9999"])
    assert code == 2
    assert "out of range" in capsys.readouterr().err
    assert not out.exists()


def test_jump_size_without_a_position_is_an_error(tmp_path, capsys):
    code = main(["generate", str(tmp_path / "x"), "--clock-jump-ms=-1500"])
    assert code == 2
    assert "--clock-jump-at" in capsys.readouterr().err


def test_unknown_stream_is_an_error(tmp_path, capsys):
    out = make_episode_folder(tmp_path)
    capsys.readouterr()
    code = main(["replay", str(out), "--streams", "lidar"])
    assert code == 2
    assert "unknown stream" in capsys.readouterr().err


def test_drift_is_reported_and_the_limit_can_be_changed(tmp_path, capsys):
    out = make_episode_folder(tmp_path, "--clock-drift-ppm", "250")
    capsys.readouterr()
    assert main(["report", str(out)]) == 1
    assert "drift +250.0 ppm exceeds the 100 ppm limit" in capsys.readouterr().out
    assert main(["report", str(out), "--max-drift-ppm", "300"]) == 0


def test_python_dash_m_robosync_works(tmp_path):
    out = make_episode_folder(tmp_path)
    result = subprocess.run(
        [sys.executable, "-m", "robosync", "report", str(out)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "Verdict: OK" in result.stdout