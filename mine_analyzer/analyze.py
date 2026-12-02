"""Turns a recording into samples of the HUD and splits the run into floors."""

from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import pairwise

import numpy as np

from mine_analyzer import hud, video

Log = Callable[[str], None]


@dataclass
class Sample:
    """What the HUD showed at one moment of the video."""

    time: float  # seconds from the start of the video file
    brightness: float
    hud_visible: bool = False  # clock panel, floor box and both bars were found
    floor: int | None = None
    health: float | None = None  # 0..1
    energy: float | None = None  # 0..1
    new_pickups: int = 0  # item pick-up pop-ups that appeared in this frame
    floor_box: hud.Box | None = None
    health_box: hud.Box | None = None
    energy_box: hud.Box | None = None


@dataclass
class FloorVisit:
    """One continuous stay on one floor."""

    floor: int
    first_seen: float  # first sample showing this floor
    last_seen: float  # last sample showing this floor
    samples: list[Sample] = field(default_factory=list)
    entered_at: float = 0.0  # when the floor started (after the fade-in)
    left_at: float = 0.0  # when the next floor started, or the last sample
    fade_at: float | None = None  # darkest moment of the fade that led to the next floor
    partial_start: bool = False  # the clip started while already on this floor
    partial_end: bool = False  # the clip ended on this floor

    @property
    def seconds(self) -> float:
        return round(self.left_at - self.entered_at, 2)


class PickupTracker:
    """Counts item pick-up pop-ups that were not on screen in the previous frame.

    Each pop-up is recognised by its label text. Picking up more of an item while its
    pop-up is still showing only raises the small count on the icon, so that is not
    counted again; once the pop-up has faded, the next pick-up counts as a new one.
    """

    def __init__(self, tolerance: float = 0.12) -> None:
        self.tolerance = tolerance
        self._previous: list[np.ndarray] = []

    def _seen_before(self, signature: np.ndarray) -> bool:
        return any(np.mean(signature != old) < self.tolerance for old in self._previous)

    def update(self, signatures: list[np.ndarray]) -> int:
        new = sum(1 for signature in signatures if not self._seen_before(signature))
        self._previous = signatures
        return new


class _ReadCache:
    """Reuses the last floor reading while the digit pixels stay (almost) the same."""

    def __init__(self, tolerance: float = 0.03) -> None:
        self.tolerance = tolerance
        self._last_pixels: np.ndarray | None = None
        self._last_value: int | None = None
        self.reads = 0

    def read(self, pixels: np.ndarray, reader: Callable[[], int | None]) -> int | None:
        last = self._last_pixels
        if last is not None and last.shape == pixels.shape:
            changed = np.count_nonzero(last != pixels) / max(1, np.count_nonzero(last | pixels))
            if changed < self.tolerance:
                return self._last_value
        self.reads += 1
        self._last_pixels, self._last_value = pixels, reader()
        return self._last_value


def read_sample(
    time_s: float, frame: np.ndarray, floor_cache: _ReadCache, pickups: PickupTracker
) -> Sample:
    sample = Sample(time=round(time_s, 3), brightness=round(hud.brightness(frame), 1))
    panel = hud.find_clock_panel(frame)
    if panel is None:
        return sample
    floor_box = hud.find_floor_box(frame, panel.scale)
    bars = hud.find_bars(frame, panel.scale)
    if floor_box is None or bars is None:
        return sample
    sample.hud_visible = True
    sample.floor_box = floor_box
    sample.health_box, sample.energy_box = bars[0].box, bars[1].box
    sample.health, sample.energy = bars[0].fraction, bars[1].fraction
    floor_crop = hud.crop(frame, floor_box)
    sample.floor = floor_cache.read(hud.digit_pixels(floor_crop), lambda: hud.read_floor(floor_crop))
    popups = hud.find_pickup_popups(frame, panel.scale)
    sample.new_pickups = pickups.update([hud.popup_signature(frame, box) for box in popups])
    return sample


def collect_samples(
    path: str,
    info: video.VideoInfo,
    sample_fps: float,
    start: float = 0.0,
    duration: float | None = None,
    log: Log = print,
    progress: Callable[[float], None] | None = None,
) -> list[Sample]:
    """Read every sampled frame. progress(fraction) is called as frames are read."""
    end = info.duration if duration is None else min(info.duration, start + duration)
    span = max(end - start, 0.001)
    floor_cache, pickups = _ReadCache(), PickupTracker()
    samples: list[Sample] = []
    hidden_since: float | None = None
    last_floor: int | None = None
    pending: Sample | None = None
    for time_s, frame in video.iter_frames(path, info, sample_fps, start, duration):
        sample = read_sample(time_s, frame, floor_cache, pickups)
        if not sample.hud_visible and hidden_since is None:
            hidden_since = sample.time
        if sample.hud_visible and hidden_since is not None:
            log(f"HUD hidden {clock(hidden_since)}-{clock(sample.time)} (menu, fade or overlay)")
            hidden_since = None
        # Log a floor once it is read twice in a row, so one-frame misreads stay quiet
        if sample.floor is not None and sample.floor != last_floor:
            if pending and pending.floor == sample.floor:
                log(f"floor {sample.floor} read at {clock(pending.time)}")
                last_floor, pending = sample.floor, None
            else:
                pending = sample
        samples.append(sample)
        if progress:
            progress(min(1.0, (sample.time - start) / span))
    if hidden_since is not None:
        log(f"HUD hidden from {clock(hidden_since)} to the end")
    log(f"read {len(samples)} frames · {floor_cache.reads} floor-number reads")
    return samples


def clock(seconds: float) -> str:
    """Video time as mm:ss.s."""
    minutes, secs = divmod(seconds, 60)
    return f"{int(minutes):02d}:{secs:04.1f}"


def stable_floor_runs(samples: list[Sample], min_run: int = 2) -> list[tuple[int, list[Sample]]]:
    """Group readings into runs of one floor, dropping short misreads.

    A run shorter than min_run readings is treated as a misread unless it is the
    only reading at the very end of the clip.
    """
    readings = [s for s in samples if s.hud_visible and s.floor is not None]
    runs: list[tuple[int, list[Sample]]] = []
    for sample in readings:
        if runs and runs[-1][0] == sample.floor:
            runs[-1][1].append(sample)
        else:
            runs.append((sample.floor, [sample]))
    kept = [run for i, run in enumerate(runs) if len(run[1]) >= min_run or i == len(runs) - 1]
    # A short reading between two runs of the same floor (42, 4, 42) is a misread too:
    # nobody leaves a floor and comes back within a second and a half.
    kept = [
        run
        for i, run in enumerate(kept)
        if not (
            0 < i < len(kept) - 1
            and kept[i - 1][0] == kept[i + 1][0] != run[0]
            and run[1][-1].time - run[1][0].time < 1.5
        )
    ]
    merged: list[tuple[int, list[Sample]]] = []
    for floor, run in kept:
        if merged and merged[-1][0] == floor:
            merged[-1][1].extend(run)
        else:
            merged.append((floor, list(run)))
    return merged


def split_floors(samples: list[Sample]) -> list[FloorVisit]:
    """Split the samples into floor visits, timing each change by its fade to black."""
    runs = stable_floor_runs(samples)
    visits = [FloorVisit(floor, run[0].time, run[-1].time, run) for floor, run in runs]
    if not visits:
        return []
    for current, following in pairwise(visits):
        between = [s for s in samples if current.last_seen < s.time < following.first_seen]
        if between:
            darkest = min(between, key=lambda s: s.brightness)
            current.fade_at = darkest.time
        following.entered_at = following.first_seen
        current.left_at = following.first_seen
    first, last = visits[0], visits[-1]
    first.entered_at = first.first_seen
    first.partial_start = True
    last.left_at = last.last_seen
    last.partial_end = True
    return visits


@dataclass
class HealthDrop:
    time: float  # video seconds of the first sample after the drop
    floor: int | None
    before: float
    after: float

    @property
    def amount(self) -> float:
        return round(self.before - self.after, 3)


def smooth(values: list[float], window: int = 3) -> list[float]:
    """Median of each value and its neighbours, to remove one-frame misreads."""
    half = window // 2
    return [float(np.median(values[max(0, i - half) : i + half + 1])) for i in range(len(values))]


def health_drops(
    visits: list[FloorVisit],
    threshold: float = 0.012,
    heal_threshold: float = 0.02,
    merge_seconds: float = 1.0,
) -> list[HealthDrop]:
    """Moments where the health bar fell by at least `threshold` of its length.

    The default is about two pixels of the bar at 1280 px frame width. The bar edge
    can flicker by one pixel for many seconds, so the level only moves up again after
    a real rise (eating), not after a one-pixel wiggle. The bar slides down over a
    few frames, so drops less than merge_seconds apart count as one hit.
    """
    drops: list[HealthDrop] = []
    for visit in visits:
        visible = [s for s in visit.samples if s.health is not None]
        if len(visible) < 2:
            continue
        levels = smooth([s.health for s in visible])
        reference, reference_index = levels[0], 0  # the last level we are sure of
        last_drop_end = -1e9
        for i in range(1, len(levels)):
            if levels[i] >= reference + heal_threshold:
                reference, reference_index = levels[i], i  # ate or drank
            elif levels[i] <= reference - threshold:
                # the hit starts where the bar first fell clearly, not at an earlier flicker
                start = next(
                    j
                    for j in range(reference_index + 1, i + 1)
                    if levels[j] <= reference - threshold / 2
                )
                recent = drops[-1] if drops and drops[-1].floor == visit.floor else None
                if recent and visible[start].time - last_drop_end <= merge_seconds:
                    recent.after = levels[i]  # the bar is still sliding down from the same hit
                else:
                    drops.append(
                        HealthDrop(visible[start].time, visit.floor, round(reference, 3), levels[i])
                    )
                last_drop_end = visible[i].time
                reference, reference_index = levels[i], i
    return drops


@dataclass
class FoodEvent:
    """Eating or drinking, seen as health and/or energy jumping up."""

    time: float
    floor: int | None
    health_gain: float
    energy_gain: float


def food_events(
    visits: list[FloorVisit], threshold: float = 0.02, merge_seconds: float = 1.5
) -> list[FoodEvent]:
    """Moments where health or energy rose by at least `threshold` of the bar.

    In the mines neither bar refills by itself, so a rise means food or a drink.
    The bars fill over a few frames, so rises less than merge_seconds apart are one event.
    """
    events: list[FoodEvent] = []
    for visit in visits:
        visible = [s for s in visit.samples if s.health is not None]
        if len(visible) < 2:
            continue
        health = smooth([s.health for s in visible])
        energy = smooth([s.energy for s in visible])
        last_rise_end = -1e9
        for i in range(1, len(visible)):
            health_gain = max(0.0, health[i] - health[i - 1])
            energy_gain = max(0.0, energy[i] - energy[i - 1])
            if health_gain < 0.004 and energy_gain < 0.004:  # under one bar pixel
                continue
            recent = events[-1] if events and events[-1].floor == visit.floor else None
            if recent and visible[i].time - last_rise_end <= merge_seconds:
                recent.health_gain += health_gain
                recent.energy_gain += energy_gain
            else:
                events.append(FoodEvent(visible[i].time, visit.floor, health_gain, energy_gain))
            last_rise_end = visible[i].time
    kept = [e for e in events if max(e.health_gain, e.energy_gain) >= threshold]
    for event in kept:
        event.health_gain = round(event.health_gain, 3)
        event.energy_gain = round(event.energy_gain, 3)
    return kept


@dataclass
class FloorStats:
    health_start: float | None
    health_end: float | None
    health_lost: float  # sum of the health drops on this floor (healing is not subtracted)
    hits: int
    energy_start: float | None
    energy_end: float | None
    energy_used: float  # sum of the energy decreases on this floor (eating is not subtracted)
    pickups: int  # item pick-up pop-ups that appeared on this floor
    meals: int  # times food or drink was eaten on this floor
    hidden_seconds: float  # time on this floor with the HUD hidden (menus)


def floor_stats(
    visit: FloorVisit,
    samples: list[Sample],
    drops: list[HealthDrop],
    meals: list[FoodEvent],
    sample_fps: float,
) -> FloorStats:
    visible = [s for s in visit.samples if s.health is not None]
    health = smooth([s.health for s in visible]) if visible else []
    energy = smooth([s.energy for s in visible]) if visible else []
    own_drops = [d for d in drops if visit.first_seen <= d.time <= visit.last_seen]
    energy_used = sum(max(0.0, a - b) for a, b in pairwise(energy))
    # Only gaps inside the stay count; the fade between floors is not a menu
    hidden = [
        s for s in samples if visit.first_seen < s.time < visit.last_seen and not s.hud_visible
    ]
    return FloorStats(
        health_start=health[0] if health else None,
        health_end=health[-1] if health else None,
        health_lost=round(sum(d.amount for d in own_drops), 3),
        hits=len(own_drops),
        energy_start=energy[0] if energy else None,
        energy_end=energy[-1] if energy else None,
        energy_used=round(energy_used, 3),
        pickups=sum(s.new_pickups for s in visit.samples),
        meals=sum(1 for m in meals if visit.first_seen <= m.time <= visit.last_seen),
        hidden_seconds=round(len(hidden) / sample_fps, 2),
    )
