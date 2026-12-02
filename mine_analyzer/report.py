"""Runs the full analysis and turns it into a table, a summary and saved files."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import cv2
import pandas as pd

from mine_analyzer import analyze, hud, video
from mine_analyzer.analyze import Log, clock


class NoHudError(video.VideoError):
    """The clip never showed the mine HUD."""


@dataclass
class Result:
    data: dict  # everything, JSON-ready
    table: pd.DataFrame  # one row per floor visit


def _percent(value: float | None) -> float | None:
    return None if value is None else round(value * 100, 1)


def _change(start: float | None, end: float | None) -> float | None:
    return None if start is None or end is None else round((end - start) * 100, 1)


def _save_evidence(
    path: str, info: video.VideoInfo, sample: analyze.Sample, folder: Path, name: str
) -> dict:
    """Save the floor-number and bar crops the program read at one moment."""
    frame = video.extract_frame(path, sample.time, info)
    files = {}
    if sample.floor_box:
        file = folder / f"{name}_floor.png"
        cv2.imwrite(str(file), hud.crop(frame, sample.floor_box, pad=4))
        files["floor_crop"] = file.name
    if sample.health_box and sample.energy_box:
        x = sample.health_box[0] - 6
        y = min(sample.health_box[1], sample.energy_box[1]) - 6
        right = sample.energy_box[0] + sample.energy_box[2] + 6
        bottom = max(b[1] + b[3] for b in (sample.health_box, sample.energy_box)) + 6
        file = folder / f"{name}_bars.png"
        cv2.imwrite(str(file), frame[y:bottom, x:right])
        files["bars_crop"] = file.name
    return {"time": sample.time, **files}


def run(
    path: str,
    source: str,
    out_dir: Path,
    sample_fps: float = 4.0,
    start: float = 0.0,
    duration: float | None = None,
    log: Log = print,
    progress: Callable[[float], None] | None = None,
) -> Result:
    info = video.probe(path)
    if start >= info.duration:
        raise video.VideoError(f"Start time {clock(start)} is past the end of the video.")
    log(
        f"video {info.width}x{info.height} · {info.fps:.0f} fps · {clock(info.duration)}"
        f" · audio {'yes' if info.has_audio else 'no'}"
    )
    span = (duration if duration is not None else info.duration - start)
    log(f"sampling {sample_fps:g} frames per second from {clock(start)} for {clock(span)}")
    samples = analyze.collect_samples(path, info, sample_fps, start, duration, log, progress)
    visible = [s for s in samples if s.hud_visible]
    if not visible:
        raise NoHudError(
            "No Stardew Valley mine HUD was found in this clip. Record inside the mines "
            "with the clock, floor number and health/energy bars on screen."
        )
    visits = analyze.split_floors(samples)
    if not visits:
        raise NoHudError("The HUD was found, but no floor number could be read.")
    drops = analyze.health_drops(visits)
    out_dir.mkdir(parents=True, exist_ok=True)

    floors = []
    for index, visit in enumerate(visits):
        stats = analyze.floor_stats(visit, samples, sample_fps)
        if visit.fade_at is not None:
            log(f"floor {visit.floor} → {visits[index + 1].floor}: fade at {clock(visit.fade_at)}")
        notes = []
        if visit.partial_start:
            notes.append("clip starts here")
        if visit.partial_end:
            notes.append("clip ends here")
        if stats.hidden_seconds:
            notes.append(f"HUD hidden {stats.hidden_seconds:g}s")
        floors.append(
            {
                "floor": visit.floor,
                "entered_at": round(visit.entered_at, 2),
                "left_at": round(visit.left_at, 2),
                "seconds": visit.seconds,
                "complete": not (visit.partial_start or visit.partial_end),
                "health_start": _percent(stats.health_start),
                "health_end": _percent(stats.health_end),
                "health_change": _change(stats.health_start, stats.health_end),
                "health_min": _percent(stats.health_min),
                "energy_start": _percent(stats.energy_start),
                "energy_end": _percent(stats.energy_end),
                "energy_change": _change(stats.energy_start, stats.energy_end),
                "game_clock_start": hud.format_clock(stats.clock_start),
                "game_clock_end": hud.format_clock(stats.clock_end),
                "game_minutes": (
                    stats.clock_end - stats.clock_start
                    if stats.clock_start is not None and stats.clock_end is not None
                    else None
                ),
                "hidden_seconds": stats.hidden_seconds,
                "notes": ", ".join(notes),
                "evidence": _save_evidence(
                    path, info, visit.samples[0], out_dir, f"floor{visit.floor}_{index}"
                ),
            }
        )
    by_time = {s.time: s for s in samples}
    drop_rows = []
    for number, drop in enumerate(drops):
        log(f"health drop on floor {drop.floor} at {clock(drop.time)} (−{drop.amount * 100:.1f}%)")
        drop_rows.append(
            {
                "time": drop.time,
                "floor": drop.floor,
                "before": _percent(drop.before),
                "after": _percent(drop.after),
                "amount": _percent(drop.amount),
                "evidence": _save_evidence(path, info, by_time[drop.time], out_dir, f"drop{number}"),
            }
        )

    summary = summarize(floors, drop_rows)
    data = {
        "video": {
            "source": source,
            "file": Path(path).name,
            "width": info.width,
            "height": info.height,
            "fps": round(info.fps, 2),
            "duration": round(info.duration, 2),
            "start": start,
            "end": round(start + span, 2),
            "sample_fps": sample_fps,
            "frames_read": len(samples),
            "frames_with_hud": len(visible),
        },
        "floors": floors,
        "health_drops": drop_rows,
        "summary": summary,
    }
    table = floor_table(floors)
    table.to_csv(out_dir / "results.csv", index=False)
    (out_dir / "results.json").write_text(json.dumps(data, indent=2))
    log(f"saved {out_dir / 'results.csv'} and {out_dir / 'results.json'}")
    return Result(data, table)


def summarize(floors: list[dict], drops: list[dict]) -> dict:
    complete = [f for f in floors if f["complete"]]
    timed = complete or floors
    slowest = max(timed, key=lambda f: f["seconds"])
    losses = [f for f in floors if (f["health_change"] or 0) < 0]
    worst = min(losses, key=lambda f: f["health_change"]) if losses else None
    energy_used = sum(-(f["energy_change"] or 0) for f in floors if (f["energy_change"] or 0) < 0)
    health_lost = sum(-f["health_change"] for f in losses)
    summary = {
        "first_floor": floors[0]["floor"],
        "last_floor": floors[-1]["floor"],
        "floor_changes": len(floors) - 1,
        "complete_floors": len(complete),
        "avg_seconds_per_floor": (
            round(sum(f["seconds"] for f in complete) / len(complete), 1) if complete else None
        ),
        "slowest_floor": slowest["floor"],
        "slowest_seconds": slowest["seconds"],
        "slowest_is_partial": not slowest["complete"],
        "health_lost": round(health_lost, 1),
        "most_health_lost_floor": worst["floor"] if worst else None,
        "most_health_lost": -worst["health_change"] if worst else 0,
        "health_drops": len(drops),
        "energy_used": round(energy_used, 1),
    }
    summary["answer"] = answer(summary)
    return summary


def answer(s: dict) -> str:
    change = "floor change" if s["floor_changes"] == 1 else "floor changes"
    first = f"This run went from floor {s['first_floor']} to {s['last_floor']}"
    parts = [f"{first} ({s['floor_changes']} {change})."]
    partial = " (the clip only shows part of it)" if s["slowest_is_partial"] else ""
    parts.append(
        f"The most time went to floor {s['slowest_floor']}: {s['slowest_seconds']:g}s{partial}."
    )
    if s["most_health_lost_floor"] is not None:
        parts.append(
            f"The most health was lost on floor {s['most_health_lost_floor']} "
            f"(−{s['most_health_lost']:g}% of the bar, {s['health_drops']} hit(s) in the clip)."
        )
    else:
        parts.append("No health was lost.")
    return " ".join(parts)


COLUMNS = {
    "floor": "Floor",
    "entered_at": "Entered (s)",
    "seconds": "Time on floor (s)",
    "health_change": "Health Δ %",
    "energy_change": "Energy Δ %",
    "game_clock_start": "Game clock in",
    "game_clock_end": "Game clock out",
    "notes": "Notes",
}


def floor_table(floors: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([{label: f[key] for key, label in COLUMNS.items()} for f in floors])
