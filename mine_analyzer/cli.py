"""Command line: mine-analyzer CLIP [--start mm:ss] [--duration mm:ss]."""

import argparse
import sys
from pathlib import Path

from mine_analyzer import ocr_check, report, sources
from mine_analyzer.video import VideoError

DESCRIPTION = """\
Stardew Mine Analyzer: answers "where did this mine run lose time and health?"
from a gameplay recording. It reads the iPad HUD (floor number, clock, health
and energy bars) and prints one row per floor.

Input: a local video file (.mp4, .mov, .m4v, .mkv, .webm), for example an iPad
screen recording, or a link to an online video (YouTube and other sites that
yt-dlp supports). Use --start and --duration to analyse only an excerpt.

Output: a table and summary in the terminal, plus results.csv, results.json and
the HUD crops used as evidence, in the --out folder.

Needs FFmpeg and Tesseract installed (macOS: brew install ffmpeg tesseract).
Web page: mine-analyzer-web, then open http://127.0.0.1:8000
"""


def parse_time(value: str) -> float:
    """Accept seconds ('95'), mm:ss ('01:35') or hh:mm:ss."""
    try:
        parts = [float(p) for p in value.split(":")]
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"'{value}' is not a time like 95 or 01:35") from error
    if len(parts) > 3 or any(p < 0 for p in parts):
        raise argparse.ArgumentTypeError(f"'{value}' is not a time like 95 or 01:35")
    seconds = 0.0
    for part in parts:
        seconds = seconds * 60 + part
    return seconds


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mine-analyzer",
        description=DESCRIPTION,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("clip", help="video file path or https:// link")
    parser.add_argument("--start", type=parse_time, default=0.0, help="excerpt start (mm:ss)")
    parser.add_argument("--duration", type=parse_time, help="excerpt length (mm:ss)")
    parser.add_argument("--fps", type=float, default=4.0, help="frames sampled per second (4)")
    parser.add_argument("--out", type=Path, help="output folder (default: output/<clip name>)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.fps <= 0 or args.fps > 30:
        print("Error: --fps must be between 0 and 30.", file=sys.stderr)
        return 1
    try:
        ocr_check.require_tesseract()
        if sources.is_link(args.clip):
            print(f"downloading {args.clip} …")
            path = sources.download_link(args.clip, Path("output") / "downloads")
        else:
            path = sources.check_local_file(args.clip)
        out_dir = args.out or Path("output") / Path(path).stem
        result = report.run(path, args.clip, out_dir, args.fps, args.start, args.duration)
    except VideoError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print()
    print(result.table.to_string(index=False))
    print()
    print(result.data["summary"]["answer"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
