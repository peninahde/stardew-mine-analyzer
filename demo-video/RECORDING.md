# What to film: Stardew Mine Analyzer demo

You film **5 short silent clips and 1 screenshot**. No talking: explainroo adds the voice,
title cards, the stack diagram and the zooms, the same way as the patchwork and
sessions-lens videos. Filming time about 20 minutes.

Save every file into `demo-video/recordings/` with **exactly** these names.
Recordings stay out of Git and the ZIP (see `.gitignore`).

| # | File | Scene in the video | Length |
|---|---|---|---|
| A | `clip-a-upload-ice.mov` | upload and live log, recording 1 (ice) | 1–2 min (waiting is cut) |
| B | `clip-b-results-ice.mov` | results tour and the check, recording 1 | ~1.5 min |
| C | `clip-c-lava.mov` | upload, results and the check, recording 2 (lava) | ~1.5 min |
| D | `clip-d-missed.mov` | something the program missed | ~30 s |
| E | `clip-e-terminal.mov` | the same analyzer in the terminal, and the tests | ~40 s |
| — | `shot-before-fix.png` | the technical decision: the old "10 floors, 31 → 35" result | screenshot |

---

## 0. Set up (not filmed)

1. In a separate Terminal window (not the Claude app):

```bash
cd ~/code/uni/sys_dev_ai/assignment_2/stardew-mine-analyzer
git pull
uv sync
mkdir -p demo-video/recordings
uv run mine-analyzer-web
```

2. Open **Safari** (it plays the iPad's HEVC video) at `http://127.0.0.1:8000`.
   Window about 1600×1000, zoom 100 %, one tab, bookmarks bar hidden.
3. Do Not Disturb on. Close mail, Slack and personal tabs.
4. Have both recordings ready in Finder: `stardew_mines_ice.MP4` and `stardew_mines_lava.MP4`.
5. Film with `Cmd+Shift+5` → **Record Selected Window** → click the Safari window
   (for clip E: the Terminal window). Stop with the stop button in the menu bar.
   Move the mouse slowly and pause about 2 seconds on everything you click.

---

## A. `clip-a-upload-ice.mov`: upload and live log (recording 1)

1. Start on the upload page. Hold 3 s on the title and the line under it.
2. Drag `stardew_mines_ice.MP4` from Finder onto the drop zone. Hold 2 s on its name.
3. Click **ANALYZE RUN ▸**.
4. Let the live log run to the end and the results page open. (Waiting is cut later.)

## B. `clip-b-results-ice.mov`: results tour and the check (recording 1)

On the ice results page:

1. Hold 3 s on the answer at the top, then slowly point at the six tiles, left to right.
2. Click the floor **43** row's time (about `01:11.5`). The clip jumps there. Press play,
   let 3 s run so the floor box changes **42 → 43** after the fade, pause.
   Point at the floor box in the video, then at the floor crop in **What the program saw**.
3. Click a **red** dot (health drop) on floor 44 (about `02:08`). Play 2 s so the
   **H** bar visibly drops. Pause. Point at the bars crop.
4. Click the **green** diamond (ate or drank, about `02:33`). Play 2 s so both bars rise.
   Pause on the evidence panel (+health, +energy).
5. Scroll slowly through the table. Hover over **Items picked up** and **Food/drink**.
6. Click **download results.csv**. Hold 2 s.

## C. `clip-c-lava.mov`: the second recording (lava)

1. Click **Analyze another clip**, drop `stardew_mines_lava.MP4`, click analyze.
   Let it finish (cut later).
2. Hold 3 s on the answer (floors **91 → 95**) and the tiles.
3. Click the floor **93** row. Then click the largest red dot on floor 93 and play 2 s so the
   bar drops. Pause on the evidence panel.
4. Click the green diamond on floor 92 (energy jumps up). Play 2 s.
5. Scroll the table once.

## D. `clip-d-missed.mov`: something the program missed

In either results page, go to a moment where you pick up the **same item twice** while its
pop-up is still on screen (the small number on the icon goes from 1 to 2). Play it.
The analyzer counts that pop-up only once. Pause with the pop-up visible.

If you can't find one, film the inventory moment instead: a row with
**HUD hidden** in its notes, play the moment the menu covers the HUD.

## E. `clip-e-terminal.mov`: terminal and tests

In the Terminal window (font size 20, `clear` first):

```bash
uv run mine-analyzer --help
```

Hold 3 s on the "Input:" paragraph.

```bash
uv run mine-analyzer ~/path/to/stardew_mines_ice.MP4
```

Let it finish; hold 3 s on the table and the answer line.

```bash
uv run pytest -q
```

Hold 2 s on "51 passed".

## Screenshot `shot-before-fix.png`

The screenshot you already took of the old result: **Floors descended 10, floor 31 → 35,
worst on floor 2**. Save it under this name.
