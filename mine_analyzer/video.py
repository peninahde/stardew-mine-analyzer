"""Video input: probing a file and reading sampled frames through FFmpeg."""

import json
import shutil
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np

FRAME_WIDTH = 1280  # every frame is scaled to this width before analysis


class VideoError(Exception):
    """Raised when a video cannot be read."""


@dataclass
class VideoInfo:
    width: int
    height: int
    fps: float
    duration: float
    has_audio: bool


def require_tool(name: str) -> None:
    if shutil.which(name) is None:
        raise VideoError(f"'{name}' was not found. Install it and try again.")


def probe(path: str) -> VideoInfo:
    """Read size, frame rate, duration and audio presence with ffprobe."""
    require_tool("ffprobe")
    cmd = ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise VideoError(f"Could not read video '{path}': {result.stderr.strip() or 'unknown error'}")
    data = json.loads(result.stdout)
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if video is None:
        raise VideoError(f"'{path}' has no video stream.")
    width, height = int(video["width"]), int(video["height"])
    rotation = _rotation(video)
    if rotation in (90, 270):
        width, height = height, width
    num, den = video.get("r_frame_rate", "0/1").split("/")
    fps = float(num) / float(den) if float(den) else 0.0
    duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0)
    has_audio = any(s.get("codec_type") == "audio" for s in data.get("streams", []))
    return VideoInfo(width, height, fps, duration, has_audio)


def _rotation(stream: dict) -> int:
    for side in stream.get("side_data_list", []):
        if "rotation" in side:
            return abs(int(side["rotation"])) % 360
    return abs(int(stream.get("tags", {}).get("rotate", 0))) % 360


def frame_size(info: VideoInfo) -> tuple[int, int]:
    """Size of the frames iter_frames returns (FFmpeg rounds the height to even)."""
    height = round(info.height * FRAME_WIDTH / info.width / 2) * 2
    return FRAME_WIDTH, height


def iter_frames(
    path: str, info: VideoInfo, sample_fps: float, start: float = 0.0, duration: float | None = None
) -> Iterator[tuple[float, np.ndarray]]:
    """Yield (video_time_seconds, BGR frame) pairs sampled at sample_fps."""
    require_tool("ffmpeg")
    width, height = frame_size(info)
    cmd = ["ffmpeg", "-v", "error"]
    if sys.platform == "darwin":
        cmd += ["-hwaccel", "videotoolbox"]  # Apple's hardware decoder for iPad HEVC
    cmd += ["-ss", str(start), "-i", path]
    if duration is not None:
        cmd += ["-t", str(duration)]
    cmd += ["-vf", f"fps={sample_fps},scale={width}:{height}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    frame_bytes = width * height * 3
    index = 0
    try:
        while True:
            buf = proc.stdout.read(frame_bytes)
            if len(buf) < frame_bytes:
                break
            frame = np.frombuffer(buf, np.uint8).reshape(height, width, 3)
            yield start + index / sample_fps, frame
            index += 1
    finally:
        proc.stdout.close()
        err = proc.stderr.read().decode(errors="replace").strip()
        proc.wait()
    if proc.returncode not in (0, None) and index == 0:
        raise VideoError(f"FFmpeg could not decode '{path}': {err or 'unknown error'}")


def extract_frame(path: str, time_s: float, info: VideoInfo) -> np.ndarray:
    """Return one frame at time_s, at the same scale as iter_frames."""
    for _, frame in iter_frames(path, info, sample_fps=1, start=time_s, duration=1):
        return frame
    raise VideoError(f"No frame at {time_s:.2f}s in '{path}'.")
