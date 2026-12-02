from mine_analyzer.report import floor_table, summarize


def floor(number, seconds, health_lost, complete=True, energy_used=1.0):
    return {
        "floor": number,
        "entered_at": 0.0,
        "seconds": seconds,
        "complete": complete,
        "health_lost": health_lost,
        "hits": 1 if health_lost else 0,
        "energy_used": energy_used,
        "pickups": 0,
        "meals": 0,
        "notes": "",
    }


def test_summary_uses_complete_floors_for_timing():
    floors = [floor(1, 50, 0, complete=False), floor(2, 20, 10), floor(3, 30, 4), floor(4, 5, 0, False)]
    summary = summarize(floors, drops=[{}, {}], meals=[{"health_gain": 5, "energy_gain": 10}])
    assert summary["slowest_floor"] == 3
    assert summary["avg_seconds_per_floor"] == 25
    assert summary["most_health_lost_floor"] == 2
    assert summary["health_lost"] == 14
    assert summary["floor_changes"] == 3
    assert "floor 1 to 4" in summary["answer"]


def test_summary_with_no_damage():
    summary = summarize([floor(5, 10, 0, complete=False)], drops=[])
    assert summary["most_health_lost_floor"] is None
    assert "No health was lost" in summary["answer"]


def test_table_has_one_row_per_floor():
    table = floor_table([floor(1, 10, 0), floor(2, 12, 3)])
    assert list(table["Floor"]) == [1, 2]


def test_summary_counts_pickups_and_meals():
    floors = [floor(1, 10, 0, complete=False)]
    floors[0]["pickups"] = 7
    summary = summarize(floors, drops=[], meals=[{"health_gain": 5.0, "energy_gain": 20.0}])
    assert summary["pickups"] == 7
    assert summary["meals"] == 1
    assert summary["energy_gained"] == 20.0
    assert "7 item pick-up(s); ate or drank 1 time(s)" in summary["answer"]
