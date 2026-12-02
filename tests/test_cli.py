import argparse

import pytest

from mine_analyzer import cli, sources
from mine_analyzer.video import VideoError


@pytest.mark.parametrize("text,seconds", [("95", 95), ("01:35", 95), ("1:00:00", 3600), ("2.5", 2.5)])
def test_parse_time(text, seconds):
    assert cli.parse_time(text) == seconds


@pytest.mark.parametrize("text", ["abc", "-5", "1:2:3:4"])
def test_parse_time_rejects(text):
    with pytest.raises(argparse.ArgumentTypeError):
        cli.parse_time(text)


def test_is_link():
    assert sources.is_link("https://youtube.com/watch?v=x")
    assert not sources.is_link("run.mp4")


def test_missing_file(tmp_path):
    with pytest.raises(VideoError, match="File not found"):
        sources.check_local_file(str(tmp_path / "none.mp4"))


def test_folder_is_rejected(tmp_path):
    folder = tmp_path / "clip.mp4"
    folder.mkdir()
    with pytest.raises(VideoError, match="is a folder"):
        sources.check_local_file(str(folder))


def test_wrong_type_is_rejected(tmp_path):
    notes = tmp_path / "notes.txt"
    notes.write_text("x")
    with pytest.raises(VideoError, match="not a supported video type"):
        sources.check_local_file(str(notes))


def test_cli_prints_error_without_traceback(tmp_path, capsys):
    code = cli.main([str(tmp_path / "none.mp4")])
    assert code == 1
    assert "Error: File not found" in capsys.readouterr().err


def test_cli_rejects_bad_fps(capsys):
    assert cli.main(["x.mp4", "--fps", "0"]) == 1
    assert "--fps" in capsys.readouterr().err
