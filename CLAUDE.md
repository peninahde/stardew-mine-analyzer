# Rules for stardew-mine-analyzer

## Tests

- Use pytest, never unittest. Tests live in `tests/` and run with `uv run pytest`; lint with `uv run ruff check .`.
- No real recordings and no real FFmpeg in tests. HUD frames are drawn in `tests/hud_fixtures.py`, digits from the
  templates, and `ffprobe` is replaced in `tests/test_video.py`. The suite runs in well under a second.
- Swap dependencies with `monkeypatch` in the test. Do not change program code just to make it testable.
- Test logic that can break and the edge cases that matter: misreads, flicker, missing, unreadable or
  wrong-type files, bad times (including nan and inf), unwritable output. Do not test trivial things.
- Every failure the user can cause must end in one `Error: ...` line (CLI) or a 400 / failed job (web page),
  never a traceback. Write a test that causes it and checks the exact message.
- Any status the program reports (job state, progress, "done") must stay true when a step fails partway.
- Repeated setup goes in a `@pytest.fixture` or a small helper, not copied into each test.
- When a test would check the same thing with more than two inputs, use `@pytest.mark.parametrize`.
