# stardew-mine-analyzer

I play Stardew Valley with friends and got curious about what a mine run costs in time and health. This tool works it out from a screen recording. I built it for an exercise in my Advanced Systems Development Using AI course.

[Watch the demo](https://drive.google.com/file/d/1PCsBNDpzt33HJSbqp72h5botko2DvGOz/view)

## What it does

- Reports time, health lost and energy used on each floor
- Counts item pick-ups and when you ate or drank
- In the web page, jumps the video to any floor or hit

## How it works

FFmpeg samples four frames a second, and OpenCV finds the floor number and the health and energy bars by their colors. Floor digits are matched against templates of the game's pixel font. The results come out as a table in the terminal or on a small FastAPI web page.

## Run it

You need Python 3.12 or 3.13, [uv](https://docs.astral.sh/uv/) and FFmpeg (`brew install ffmpeg` on macOS).

```bash
uv sync
uv run mine-analyzer-web        # then open http://127.0.0.1:8000
```

Or from the terminal, with `uv run mine-analyzer --help` for the options:

```bash
uv run mine-analyzer path/to/clip.mp4
```

It reads iPad screen recordings made inside the mines (.mp4, .mov, .m4v, .mkv or .webm). Tests run with `uv run pytest`.

## What I learned

General OCR isn't great with pixel fonts. Tesseract read a red 92 as 2 or 32, so I match the digits against templates instead. Next I'd check the 0, 6, 7 and 8 templates against real recordings, since I built those from the other digits' shapes.

Fan-made student project, not affiliated with ConcernedApe, the developer of Stardew Valley.
