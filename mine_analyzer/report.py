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
            "with the floor number and health/energy bars on screen."
        )
    visits = analyze.split_floors(samples)
    if not visits:
        raise NoHudError("The HUD was found, but no floor number could be read.")
    drops = analyze.health_drops(visits)
    meals = analyze.food_events(visits)
    out_dir.mkdir(parents=True, exist_ok=True)

    floors = []
    for index, visit in enumerate(visits):
        stats = analyze.floor_stats(visit, samples, drops, meals, sample_fps)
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
                "health_lost": _percent(stats.health_lost),
                "hits": stats.hits,
                "energy_start": _percent(stats.energy_start),
                "energy_end": _percent(stats.energy_end),
                "energy_used": _percent(stats.energy_used),
                "pickups": stats.pickups,
                "meals": stats.meals,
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

    meal_rows = []
    for number, meal in enumerate(meals):
        log(
            f"ate or drank on floor {meal.floor} at {clock(meal.time)} "
            f"(+{meal.health_gain * 100:.1f}% health, +{meal.energy_gain * 100:.1f}% energy)"
        )
        meal_rows.append(
            {
                "time": meal.time,
                "floor": meal.floor,
                "health_gain": _percent(meal.health_gain),
                "energy_gain": _percent(meal.energy_gain),
                "evidence": _save_evidence(path, info, by_time[meal.time], out_dir, f"meal{number}"),
            }
        )
    pickups = sum(f["pickups"] for f in floors)
    log(f"{pickups} item pick-up pop-up(s) seen")

    summary = summarize(floors, drop_rows, meal_rows)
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
        "food_events": meal_rows,
        "summary": summary,
    }
    table = floor_table(floors)
    table.to_csv(out_dir / "results.csv", index=False)
    (out_dir / "results.json").write_text(json.dumps(data, indent=2))
    log(f"saved {out_dir / 'results.csv'} and {out_dir / 'results.json'}")
    return Result(data, table)


def summarize(floors: list[dict], drops: list[dict], meals: list[dict] | None = None) -> dict:
    meals = meals or []
    complete = [f for f in floors if f["complete"]]
    timed = complete or floors
    slowest = max(timed, key=lambda f: f["seconds"])
    hurt = [f for f in floors if f["health_lost"]]
    worst = max(hurt, key=lambda f: f["health_lost"]) if hurt else None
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
        "health_lost": round(sum(f["health_lost"] for f in floors), 1),
        "most_health_lost_floor": worst["floor"] if worst else None,
        "most_health_lost": worst["health_lost"] if worst else 0,
        "health_drops": len(drops),
        "energy_used": round(sum(f["energy_used"] for f in floors), 1),
        "pickups": sum(f.get("pickups", 0) for f in floors),
        "meals": len(meals),
        "health_gained": round(sum(m["health_gain"] for m in meals), 1),
        "energy_gained": round(sum(m["energy_gain"] for m in meals), 1),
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
            f"(−{s['most_health_lost']:g}% of the bar; {s['health_drops']} hit(s) in the whole clip)."
        )
    else:
        parts.append("No health was lost.")
    meals = s.get("meals", 0)
    eaten = f"ate or drank {meals} time(s)" if meals else "did not eat or drink"
    parts.append(f"{s.get('pickups', 0)} item pick-up(s); {eaten}.")
    return " ".join(parts)


COLUMNS = {
    "floor": "Floor",
    "entered_at": "Entered (s)",
    "seconds": "Time on floor (s)",
    "health_lost": "Health lost %",
    "hits": "Hits",
    "energy_used": "Energy used %",
    "pickups": "Items picked up",
    "meals": "Food/drink",
    "notes": "Notes",
}


def floor_table(floors: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([{label: f[key] for key, label in COLUMNS.items()} for f in floors])
