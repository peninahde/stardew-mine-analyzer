"""Finding and reading the iPad HUD of Stardew Valley in one frame.

Every element is found by its own colours instead of fixed pixel positions,
so different iPad models and UI zoom levels still work.
"""

from dataclasses import dataclass

import cv2
import numpy as np

from mine_analyzer import digits

Box = tuple[int, int, int, int]  # x, y, width, height

# Colours sampled from iPad recordings (BGR order, as OpenCV uses)
CLOCK_FACE_BGR = np.array([115, 200, 254])  # parchment inside the date and time boxes
# (the clock panel is only used to find the HUD and its size; its text is not read)
FLOOR_BOX_BGR = np.array([33, 33, 49])  # dark inside of the floor-number box
REFERENCE_CLOCK_HEIGHT = 28.4  # date-box height at 1280 px frame width, normal zoom


@dataclass
class ClockPanel:
    date_box: Box
    time_box: Box

    @property
    def scale(self) -> float:
        """UI size relative to the reference recording."""
        return self.date_box[3] / REFERENCE_CLOCK_HEIGHT


@dataclass
class Bar:
    box: Box  # inside of the bar, from its top to its bottom
    fraction: float  # 0.0 empty .. 1.0 full


def _components(mask: np.ndarray) -> list[Box]:
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=4)
    return [tuple(int(v) for v in stats[i][:4]) for i in range(1, count)]


def find_clock_panel(frame: np.ndarray) -> ClockPanel | None:
    """Find the date and time boxes in the top-right corner.

    Returns None when a menu or overlay covers the HUD (the panel is dimmed then).
    """
    height, width = frame.shape[:2]
    top, left = 0, width // 2
    region = frame[top : height // 4, left:]
    distance = np.abs(region.astype(np.int16) - CLOCK_FACE_BGR).sum(axis=2)
    boxes = [
        (x + left, y + top, w, h)
        for x, y, w, h in _components(distance < 45)
        if w > 2 * h and h > height * 0.012
    ]
    boxes.sort(key=lambda b: b[2] * b[3], reverse=True)
    for i, first in enumerate(boxes[:4]):
        for second in boxes[i + 1 : 4]:
            same_row = abs(first[1] - second[1]) < first[3] * 0.5
            similar = 0.7 < first[3] / second[3] < 1.4
            if same_row and similar:
                date_box, time_box = sorted((first, second), key=lambda b: b[0])
                return ClockPanel(date_box, time_box)
    return None


def find_floor_box(frame: np.ndarray, scale: float) -> Box | None:
    """Find the dark floor-number box in the top-left corner."""
    height, width = frame.shape[:2]
    region = frame[: int(height * 0.15), : int(width * 0.2)]
    distance = np.abs(region.astype(np.int16) - FLOOR_BOX_BGR).sum(axis=2)
    mask = (distance < 30).astype(np.uint8)
    # Close the gaps the digits cut into the box before measuring it
    kernel = np.ones((max(3, int(6 * scale)),) * 2, np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    expected = 40 * scale
    candidates = [
        b
        for b in _components(mask)
        if 0.6 * expected < b[3] < 1.6 * expected and 0.6 * expected < b[2] < 3.5 * expected
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda b: b[2] * b[3])


def digit_pixels(crop: np.ndarray) -> np.ndarray:
    """True where the floor digits are.

    The floor digits change colour with the mine section, so this keeps any
    bright, strongly coloured pixel instead of one fixed colour.
    """
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    return (hsv[:, :, 1] > 110) & (hsv[:, :, 2] > 140)


def _fill_mask(hsv: np.ndarray) -> np.ndarray:
    """Pixels coloured like a bar's fill: green, yellow, orange or red.

    The fill turns from green through yellow and orange to red as the bar empties.
    The bar's dark-orange frame (hue 8-15) is left out.
    """
    hue, sat, val = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    fill_hue = (hue < 7) | ((hue >= 18) & (hue <= 90)) | (hue > 170)
    return fill_hue & (sat > 180) & (val > 170)


def _empty_mask(hsv: np.ndarray) -> np.ndarray:
    """Pixels coloured like the tan, empty part of a bar."""
    hue, sat, val = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    return (hue >= 10) & (hue <= 22) & (sat > 80) & (sat < 175) & (val > 200)


def find_bars(frame: np.ndarray, scale: float) -> tuple[Bar, Bar] | None:
    """Find the health (left) and energy (right) bars in the bottom-right corner."""
    height, width = frame.shape[:2]
    left, top = int(width * 0.85), int(height * 0.5)
    hsv = cv2.cvtColor(frame[top:, left:], cv2.COLOR_BGR2HSV)
    fill, empty = _fill_mask(hsv), _empty_mask(hsv)
    empty_only = empty & ~fill
    inside = cv2.morphologyEx(
        (fill | empty).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 1), np.uint8)
    )
    columns = [
        b for b in _components(inside) if b[3] > 3 * b[2] and b[3] > 60 * scale and b[2] >= 3
    ]
    if len(columns) < 2:
        return None
    health_box, energy_box = sorted(
        sorted(columns, key=lambda b: b[3], reverse=True)[:2], key=lambda b: b[0]
    )
    bars = []
    for x, y, w, h in (health_box, energy_box):
        columns = slice(x + w // 2 - 1, x + w // 2 + 2)
        filled = fill[y : y + h, columns].any(axis=1).sum()
        empty = (empty_only[y : y + h, columns].all(axis=1)).sum()
        fraction = filled / max(1, filled + empty)
        bars.append(Bar((x + left, y + top, w, h), round(float(fraction), 3)))
    return bars[0], bars[1]


POPUP_FACE_BGR = np.array([122, 207, 255])  # parchment of the item pick-up pop-ups


def find_pickup_popups(frame: np.ndarray, scale: float) -> list[Box]:
    """Find the name labels of the item pick-up pop-ups in the bottom-left corner.

    Fading pop-ups are darker, so they drop out of this colour match on their own.
    """
    height, width = frame.shape[:2]
    left, top = int(width * 0.03), int(height * 0.45)
    region = frame[top:, left : int(width * 0.3)]
    distance = np.abs(region.astype(np.int16) - POPUP_FACE_BGR).sum(axis=2)
    expected_height = 24 * scale
    return [
        (x + left, y + top, w, h)
        for x, y, w, h in _components(distance < 30)
        if expected_height < h < 1.6 * expected_height and w > 1.3 * h
    ]


def popup_signature(frame: np.ndarray, box: Box) -> np.ndarray:
    """The label text as a small black-and-white picture, for telling pop-ups apart."""
    gray = cv2.cvtColor(crop(frame, box), cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (48, 12), interpolation=cv2.INTER_AREA)
    return small < 140


def brightness(frame: np.ndarray) -> float:
    """Mean brightness (0-255) of the play area, without the HUD edges."""
    height, width = frame.shape[:2]
    middle = frame[int(height * 0.15) : int(height * 0.85), int(width * 0.15) : int(width * 0.8)]
    return float(cv2.cvtColor(middle, cv2.COLOR_BGR2GRAY).mean())


def crop(frame: np.ndarray, box: Box, pad: int = 0) -> np.ndarray:
    x, y, w, h = box
    return frame[max(0, y - pad) : y + h + pad, max(0, x - pad) : x + w + pad]


def read_floor(box_crop: np.ndarray) -> int | None:
    """Read the floor number by matching its pixel-font digits (see digits.py)."""
    return digits.read_number(digit_pixels(box_crop))
