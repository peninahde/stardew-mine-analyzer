import pytest

from mine_analyzer import hud
from tests.hud_fixtures import make_frame


def test_clock_panel_found_and_scale_near_one():
    panel = hud.find_clock_panel(make_frame())
    assert panel is not None
    assert panel.date_box[0] < panel.time_box[0]
    assert panel.scale == pytest.approx(1.0, abs=0.1)


def test_no_hud_when_panel_missing():
    assert hud.find_clock_panel(make_frame(with_hud=False)) is None


def test_floor_box_found():
    frame = make_frame()
    box = hud.find_floor_box(frame, hud.find_clock_panel(frame).scale)
    assert box is not None
    assert 60 <= box[0] <= 75 and box[3] > 30


@pytest.mark.parametrize("health,energy", [(1.0, 1.0), (0.5, 0.8), (0.25, 0.1)])
def test_bar_fractions(health, energy):
    frame = make_frame(health=health, energy=energy)
    bars = hud.find_bars(frame, 1.0)
    assert bars is not None
    assert bars[0].fraction == pytest.approx(health, abs=0.03)
    assert bars[1].fraction == pytest.approx(energy, abs=0.03)


def test_format_clock():
    assert hud.format_clock(9 * 60 + 20) == "9:20 am"
    assert hud.format_clock(25 * 60) == "1:00 am"
    assert hud.format_clock(None) == "?"
