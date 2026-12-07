import argparse
import os

import pytest

from mine_analyzer import cli, report, sources
from mine_analyzer.video import VideoError


@pytest.mark.parametrize("text,seconds", [("95", 95), ("01:35", 95), ("1:00:00", 3600), ("2.5", 2.5)])
def test_parse_time(text, seconds):
    assert cli.parse_time(text) == seconds


@pytest.mark.parametrize("text", ["abc", "-5", "1:2:3:4", "1:-2", "nan", "inf", "1:nan", ""])
def test_parse_time_rejects(text):
    with pytest.raises(argparse.ArgumentTypeError):
        cli.parse_time(text)


@pytest.fixture
def clip_path(tmp_path):
    """Make a file (or folder) in tmp_path and return its path as text."""

    def make(name: str, kind: str = "file", mode: int | None = None) -> str:
        path = tmp_path / name
        if kind == "folder":
            path.mkdir()
        elif kind == "file":
            path.write_bytes(b"x")
            if mode is not None:
                path.chmod(mode)
        return str(path)

    return make


@pytest.mark.parametrize("name,kind,mode,message", [
    ("none.mp4", "missing", None, "File not found"),
    ("clip.mp4", "folder", None, "is a folder"),
    ("notes.txt", "file", None, "not a supported video type"),
    ("locked.mp4", "file", 0o000, "permission denied"),
])
def test_unusable_files_are_rejected(clip_path, name, kind, mode, message):
    if mode == 0o000 and os.geteuid() == 0:
        pytest.skip("root can read any file")
    with pytest.raises(VideoError, match=message):
        sources.check_local_file(clip_path(name, kind, mode))


def test_cli_prints_error_without_traceback(tmp_path, capsys):
    code = cli.main([str(tmp_path / "none.mp4")])
    assert code == 1
    assert "Error: File not found" in capsys.readouterr().err


@pytest.mark.parametrize("fps", ["0", "-1", "31", "nan", "inf"])
def test_cli_rejects_bad_fps(capsys, fps):
    assert cli.main(["x.mp4", "--fps", fps]) == 1
    assert "Error: --fps must be between 0 and 30." in capsys.readouterr().err


def test_cli_reports_an_output_folder_it_cannot_write_without_traceback(clip_path, monkeypatch, capsys):
    def cannot_write(*args, **kwargs):
        raise PermissionError(13, "Permission denied", "/locked/results.csv")

    monkeypatch.setattr(report, "run", cannot_write)

    assert cli.main([clip_path("run.mp4"), "--out", "/locked"]) == 1
    assert capsys.readouterr().err == "Error: Permission denied: '/locked/results.csv'\n"
