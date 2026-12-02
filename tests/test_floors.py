from mine_analyzer.analyze import Sample, split_floors, stable_floor_runs


def make(times_floors, dark_at=()):
    samples = []
    for t, floor in times_floors:
        if floor is None:
            samples.append(Sample(time=t, brightness=5 if t in dark_at else 60))
        else:
            samples.append(Sample(time=t, brightness=60, hud_visible=True, floor=floor))
    return samples


def test_single_misread_is_dropped():
    samples = make([(0, 41), (1, 41), (2, 2), (3, 41), (4, 41)])
    runs = stable_floor_runs(samples)
    assert [floor for floor, _ in runs] == [41]
    assert len(runs[0][1]) == 4


def test_floor_change_timed_by_fade():
    samples = make(
        [(0, 41), (1, 41), (2, 41), (3, None), (4, None), (5, 42), (6, 42), (7, 42)], dark_at=(4,)
    )
    visits = split_floors(samples)
    assert [v.floor for v in visits] == [41, 42]
    first, second = visits
    assert first.fade_at == 4
    assert first.entered_at == 0 and first.left_at == 5 and first.seconds == 5
    assert second.entered_at == 5 and second.left_at == 7
    assert first.partial_start and not first.partial_end
    assert second.partial_end and not second.partial_start


def test_elevator_jump_kept():
    samples = make([(0, 5), (1, 5), (2, None), (3, 40), (4, 40)])
    assert [v.floor for v in split_floors(samples)] == [5, 40]


def test_no_readings_gives_no_floors():
    assert split_floors(make([(0, None), (1, None)])) == []


def bar_samples(levels, floor=41):
    return [
        Sample(time=i * 0.25, brightness=60, hud_visible=True, floor=floor, health=h, energy=1.0)
        for i, h in enumerate(levels)
    ]


def test_health_drop_found_once():
    from mine_analyzer.analyze import health_drops

    samples = bar_samples([1.0, 1.0, 1.0, 0.8, 0.8, 0.8, 0.8])
    drops = health_drops(split_floors(samples))
    assert len(drops) == 1
    assert drops[0].time == 0.75
    assert drops[0].amount == 0.2


def test_one_frame_glitch_is_not_a_drop():
    from mine_analyzer.analyze import health_drops

    assert health_drops(split_floors(bar_samples([1.0, 1.0, 0.5, 1.0, 1.0]))) == []


def test_floor_stats_start_end():
    from mine_analyzer.analyze import floor_stats, health_drops

    # hit, eat food, hit again: lost health counts both hits, not the net change
    samples = bar_samples([1.0, 1.0, 0.8, 0.8, 0.8, 1.0, 1.0, 1.0, 0.7, 0.7, 0.7])
    visits = split_floors(samples)
    drops = health_drops(visits)
    stats = floor_stats(visits[0], samples, drops, [], sample_fps=4)
    assert stats.health_start == 1.0
    assert stats.health_end == 0.7
    assert stats.hits == 2
    assert abs(stats.health_lost - 0.5) < 1e-9
    assert stats.hidden_seconds == 0


def test_bar_sliding_over_two_frames_is_one_hit():
    from mine_analyzer.analyze import health_drops

    samples = bar_samples([1.0, 1.0, 1.0, 0.99, 0.98, 0.98, 0.98, 0.98, 0.98, 0.98, 0.98])
    drops = health_drops(split_floors(samples))
    assert len(drops) == 1
    assert drops[0].after == 0.98


def test_eating_is_one_food_event():
    from mine_analyzer.analyze import food_events

    samples = [
        Sample(time=i * 0.25, brightness=60, hud_visible=True, floor=41, health=h, energy=e)
        for i, (h, e) in enumerate(
            [(0.5, 0.4), (0.5, 0.4), (0.5, 0.4), (0.6, 0.5), (0.7, 0.6), (0.7, 0.6), (0.7, 0.6)]
        )
    ]
    events = food_events(split_floors(samples))
    assert len(events) == 1
    assert abs(events[0].health_gain - 0.2) < 0.01
    assert abs(events[0].energy_gain - 0.2) < 0.01


def test_pickup_tracker_counts_new_popups_only():
    import numpy as np

    from mine_analyzer.analyze import PickupTracker

    iron, coal = np.zeros((12, 48), bool), np.ones((12, 48), bool)
    tracker = PickupTracker()
    assert tracker.update([iron]) == 1
    assert tracker.update([iron]) == 0  # same pop-up still showing
    assert tracker.update([coal, iron]) == 1
    assert tracker.update([]) == 0  # pop-ups faded
    assert tracker.update([iron]) == 1  # picked up again after fading


def test_short_misread_between_same_floor_is_dropped():
    samples = make([(0, 42), (0.25, 42), (0.5, 4), (0.75, 4), (1.0, 42), (1.25, 42)])
    assert [v.floor for v in split_floors(samples)] == [42]


def test_one_pixel_flicker_is_not_a_hit():
    from mine_analyzer.analyze import health_drops

    flicker = [0.891, 0.891, 0.891, 0.884, 0.884, 0.884, 0.891, 0.891, 0.891, 0.884, 0.884, 0.884]
    assert health_drops(split_floors(bar_samples(flicker))) == []
