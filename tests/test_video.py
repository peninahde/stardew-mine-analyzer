"""probe(): turning ffprobe's answer (or its failure) into VideoInfo or a VideoError.
ffprobe itself is replaced, so these run without FFmpeg."""

import json
import subprocess

import pytest

from mine_analyzer import video


def stream(**extra) -> dict:
    return {"codec_type": "video", "width": 1920, "height": 1080, "r_frame_rate": "60/1", **extra}


@pytest.fixture
def ffprobe(monkeypatch):
    """Set .answer (a dict for ffprobe's JSON) or .error (stderr text) before calling probe()."""

    class FakeProbe:
        def __init__(self):
            self.answer: dict = {}
            self.error: str | None = None

        def __call__(self, cmd, **kwargs):
            if self.error is not None:
                return subprocess.CompletedProcess(cmd, 1, "", self.error)
            return subprocess.CompletedProcess(cmd, 0, json.dumps(self.answer), "")

    fake = FakeProbe()
    monkeypatch.setattr(video, "require_tool", lambda name: None)
    monkeypatch.setattr(subprocess, "run", fake)
    return fake


def test_size_rate_duration_and_audio_are_read(ffprobe):
    ffprobe.answer = {"streams": [stream(), {"codec_type": "audio"}], "format": {"duration": "250.5"}}
    assert video.probe("clip.mp4") == video.VideoInfo(1920, 1080, 60.0, 250.5, True)


@pytest.mark.parametrize("extra", [
    {"side_data_list": [{"rotation": -90}]},
    {"tags": {"rotate": "270"}},
])
def test_a_portrait_recording_swaps_width_and_height(ffprobe, extra):
    ffprobe.answer = {"streams": [stream(**extra)], "format": {"duration": "10"}}
    info = video.probe("clip.mov")
    assert (info.width, info.height) == (1080, 1920)


def test_a_zero_frame_rate_does_not_divide_by_zero(ffprobe):
    ffprobe.answer = {"streams": [stream(r_frame_rate="0/0")], "format": {}}
    info = video.probe("clip.mp4")
    assert (info.fps, info.duration) == (0.0, 0.0)


@pytest.mark.parametrize("answer,error,message", [
    (None, "moov atom not found", "Could not read video 'clip.mp4': moov atom not found"),
    (None, "", "Could not read video 'clip.mp4': unknown error"),
    ({"streams": [{"codec_type": "audio"}]}, None, "has no video stream"),
    ({}, None, "has no video stream"),
])
def test_unreadable_or_audio_only_files_raise_video_error(ffprobe, answer, error, message):
    ffprobe.answer, ffprobe.error = answer or {}, error
    with pytest.raises(video.VideoError, match=message):
        video.probe("clip.mp4")


def test_a_missing_ffmpeg_is_a_clear_error(monkeypatch):
    monkeypatch.setattr(video.shutil, "which", lambda name: None)
    with pytest.raises(video.VideoError, match="'ffprobe' was not found"):
        video.probe("clip.mp4")
