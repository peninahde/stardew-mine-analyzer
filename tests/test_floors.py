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
