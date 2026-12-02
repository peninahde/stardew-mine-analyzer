# stardew-mine-analyzer

Answers "where did this Stardew Valley mine run lose time and health?" from a
gameplay recording. It reads the iPad HUD on screen (floor number, clock,
health and energy bars) and reports one row per floor.

## Install

```
brew install ffmpeg tesseract   # macOS
uv sync
```

## Run

Web page:

```
uv run mine-analyzer-web        # then open http://127.0.0.1:8000
```

Terminal:

```
uv run mine-analyzer CLIP [--start mm:ss] [--duration mm:ss] [--fps 4] [--out folder]
uv run mine-analyzer --help
```

`CLIP` is a local video file (.mp4, .mov, .m4v, .mkv, .webm), for example an
iPad screen recording, or an https:// link to an online video (YouTube and
other sites yt-dlp supports). `--start` and `--duration` pick an excerpt.

Settings used in the demo: `--fps 4` (the default), whole clip, iPad layout.

## Tests

```
uv run pytest
uv run ruff check .
```
