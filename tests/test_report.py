from mine_analyzer.report import floor_table, summarize


def floor(number, seconds, health_change, complete=True, energy_change=-1.0):
    return {
        "floor": number,
        "entered_at": 0.0,
        "seconds": seconds,
        "complete": complete,
        "health_change": health_change,
        "energy_change": energy_change,
        "game_clock_start": "9:00 am",
        "game_clock_end": "9:10 am",
        "notes": "",
    }


def test_summary_uses_complete_floors_for_timing():
    floors = [floor(1, 50, 0, complete=False), floor(2, 20, -10), floor(3, 30, -4), floor(4, 5, 0, False)]
    summary = summarize(floors, drops=[{}, {}])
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
    table = floor_table([floor(1, 10, 0), floor(2, 12, -3)])
    assert list(table["Floor"]) == [1, 2]
