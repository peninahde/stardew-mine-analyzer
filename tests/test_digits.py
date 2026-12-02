import numpy as np
import pytest

from mine_analyzer import digits


def number_pixels(text: str, gap: int = 4) -> np.ndarray:
    """Draw a number from the digit templates, scaled up like a larger iPad UI."""
    glyphs = [np.kron(digits.TEMPLATES[d], np.ones((2, 2), bool)) for d in text]
    height = max(g.shape[0] for g in glyphs)
    parts = []
    for glyph in glyphs:
        parts += [glyph, np.zeros((height, gap), bool)]
    canvas = np.zeros((height + 10, sum(p.shape[1] for p in parts) + 10), bool)
    canvas[5 : 5 + height, 5 : 5 + sum(p.shape[1] for p in parts)] = np.hstack(parts)
    return canvas


@pytest.mark.parametrize("number", [1, 9, 41, 45, 60, 78, 92, 95, 100, 119])
def test_reads_numbers(number):
    assert digits.read_number(number_pixels(str(number))) == number


def test_speck_at_the_edge_is_ignored():
    pixels = number_pixels("45")
    pixels[0, -1] = True  # background showing at the box edge
    assert digits.read_number(pixels) == 45


def test_empty_box_reads_nothing():
    assert digits.read_number(np.zeros((30, 30), bool)) is None


def test_out_of_range_rejected():
    assert digits.read_number(number_pixels("999")) is None
