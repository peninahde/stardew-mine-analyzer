"""Where a recording comes from: a local file or a link downloaded with yt-dlp."""

import os
import re
from pathlib import Path

from mine_analyzer.video import VideoError

ACCEPTED_EXTENSIONS = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}


def is_link(value: str) -> bool:
    return bool(re.match(r"^https?://", value.strip(), re.IGNORECASE))


def check_local_file(path: str) -> str:
    """Return the path if it is a readable video file, otherwise raise VideoError."""
    file = Path(path).expanduser()
    if not file.exists():
        raise VideoError(f"File not found: {path}")
    if file.is_dir():
        raise VideoError(f"'{path}' is a folder, not a video file.")
    if file.suffix.lower() not in ACCEPTED_EXTENSIONS:
        accepted = ", ".join(sorted(ACCEPTED_EXTENSIONS))
        raise VideoError(f"'{file.name}' is not a supported video type ({accepted}).")
    if not os.access(file, os.R_OK):
        raise VideoError(f"Cannot read '{path}': permission denied.")
    return str(file)


def download_link(url: str, folder: Path) -> str:
    """Download a video link (YouTube and other sites yt-dlp supports) as MP4."""
    try:
        import yt_dlp
    except ImportError as error:
        raise VideoError("Links need yt-dlp. Install it with: uv sync") from error
    folder.mkdir(parents=True, exist_ok=True)
    options = {
        "outtmpl": str(folder / "%(id)s.%(ext)s"),
        "format": "bv*[ext=mp4][height<=1440]+ba[ext=m4a]/b[ext=mp4]/b",
        "merge_output_format": "mp4",
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "logger": _SilentLogger(),
    }
    try:
        with yt_dlp.YoutubeDL(options) as downloader:
            info = downloader.extract_info(url, download=True)
            path = downloader.prepare_filename(info)
    except Exception as error:  # yt-dlp raises many error types; all mean "no video"
        reason = str(error).removeprefix("ERROR: ").split(";")[0]
        raise VideoError(f"Could not download {url}: {reason}") from error
    mp4 = Path(path).with_suffix(".mp4")
    return str(mp4 if mp4.exists() else path)


class _SilentLogger:
    """Keeps yt-dlp quiet; errors are reported by the caller instead."""

    def debug(self, message: str) -> None:
        pass

    def info(self, message: str) -> None:
        pass

    def warning(self, message: str) -> None:
        pass

    def error(self, message: str) -> None:
        pass
