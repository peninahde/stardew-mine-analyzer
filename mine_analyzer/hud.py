"""Finding and reading the iPad HUD of Stardew Valley in one frame.

Every element is found by its own colours instead of fixed pixel positions,
so different iPad models and UI zoom levels still work.
"""

from dataclasses import dataclass

import re

import cv2
import numpy as np
import pytesseract

Box = tuple[int, int, int, int]  # x, y, width, height

# Colours sampled from iPad recordings (BGR order, as OpenCV uses)
CLOCK_FACE_BGR = np.array([115, 200, 254])  # parchment inside the date and time boxes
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


def clock_text_pixels(time_crop: np.ndarray) -> np.ndarray:
    """True where the dark clock text is (the box border is trimmed off)."""
    gray = cv2.cvtColor(time_crop, cv2.COLOR_BGR2GRAY)
    inner = gray[3:-3, 4:-4] if gray.shape[0] > 8 and gray.shape[1] > 10 else gray
    return inner < 110


def ocr_image(pixels: np.ndarray, glyph_height: int = 48, pad: int = 24) -> np.ndarray | None:
    """Black text on white, cropped to the text and scaled to a size Tesseract reads well."""
    ys, xs = np.nonzero(pixels)
    if len(ys) == 0:
        return None
    tight = pixels[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    image = np.where(tight, 0, 255).astype(np.uint8)
    factor = glyph_height / image.shape[0]
    image = cv2.resize(image, None, fx=factor, fy=factor, interpolation=cv2.INTER_NEAREST)
    # A light blur rounds the pixel-art corners, which Tesseract misreads less often
    image = cv2.GaussianBlur(image, (3, 3), 0)
    return cv2.copyMakeBorder(image, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255)


def _fill_mask(hsv: np.ndarray) -> np.ndarray:
    """Pixels coloured like a bar's fill: green, yellow or red (not the orange frame)."""
    hue, sat, val = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    fill_hue = (hue < 7) | ((hue >= 24) & (hue <= 90)) | (hue > 170)
    return fill_hue & (sat > 150) & (val > 170)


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
        center = fill[y : y + h, x + w // 2 - 1 : x + w // 2 + 2].any(axis=1)
        bars.append(Bar((x + left, y + top, w, h), round(float(center.mean()), 3)))
    return bars[0], bars[1]


def brightness(frame: np.ndarray) -> float:
    """Mean brightness (0-255) of the play area, without the HUD edges."""
    height, width = frame.shape[:2]
    middle = frame[int(height * 0.15) : int(height * 0.85), int(width * 0.15) : int(width * 0.8)]
    return float(cv2.cvtColor(middle, cv2.COLOR_BGR2GRAY).mean())


def crop(frame: np.ndarray, box: Box, pad: int = 0) -> np.ndarray:
    x, y, w, h = box
    return frame[max(0, y - pad) : y + h + pad, max(0, x - pad) : x + w + pad]


def read_floor(box_crop: np.ndarray) -> int | None:
    """Read the floor number with Tesseract OCR (digits only)."""
    image = ocr_image(digit_pixels(box_crop))
    if image is None:
        return None
    config = "--psm 7 -c tessedit_char_whitelist=0123456789"
    text = pytesseract.image_to_string(image, config=config).strip()
    if not text.isdigit():
        return None
    value = int(text)
    return value if 1 <= value <= 120 else None


CLOCK_PATTERN = re.compile(r"(\d{1,2})[:.]?(\d{2})\s*([ap])", re.IGNORECASE)


def read_clock(time_crop: np.ndarray) -> int | None:
    """Read the in-game time as minutes after midnight (2:00 am is 26 * 60)."""
    image = ocr_image(clock_text_pixels(time_crop))
    if image is None:
        return None
    config = "--psm 7 -c tessedit_char_whitelist=0123456789:apm"
    text = pytesseract.image_to_string(image, config=config).strip()
    text = text.replace(" ", "")
    # Minutes are always :00 to :50, so a 7 in the tens place is a misread 2
    text = re.sub(r"(?<=:)7(?=0)", "2", text)
    match = CLOCK_PATTERN.search(text)
    if not match:
        return None
    hour, minute, half = int(match.group(1)), int(match.group(2)), match.group(3).lower()
    if not (1 <= hour <= 12 and minute < 60 and minute % 10 == 0):  # the clock moves in 10s
        return None
    hour = hour % 12 + (12 if half == "p" else 0)
    if hour < 6:  # the game day runs from 6:00 am to 2:00 am
        hour += 24
    return hour * 60 + minute


def format_clock(minutes: int | None) -> str:
    if minutes is None:
        return "?"
    hour, minute = divmod(minutes, 60)
    hour %= 24
    half = "am" if hour < 12 else "pm"
    return f"{(hour % 12) or 12}:{minute:02d} {half}"
