"""Checks the recording file before it is analysed."""

import os
from pathlib import Path

from mine_analyzer.video import VideoError

ACCEPTED_EXTENSIONS = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}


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
