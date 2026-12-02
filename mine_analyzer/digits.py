"""Reads the floor number by matching each digit against the HUD's pixel-font digits.

General OCR (Tesseract) misread this pixel font: a red 92 came out as 2 or 32,
which turned floors 91-95 into "31-35" with false extra floors. So the floor
number is read by template matching instead. Each template is a
digit as it appears in the floor box of an iPad recording, cut out at 1280 px
frame width ('#' = digit pixel). Digits 1-5 and 9 were measured from recordings;
0, 6, 7 and 8 were built from the same font's strokes (6 is the 9 turned upside
down, 8 is the 9's loop twice) and should be checked when a recording shows them.
"""

import cv2
import numpy as np

_TEMPLATES = {
    "0": """
....####..
..######..
..########
####..####
####..####
####..####
####..####
####..####
####..####
####..####
####..####
####..####
####..####
####..####
####..####
####..####
##########
..########
..######..
....####..""",
    "1": """
....####....
..######....
..######....
########....
########....
##..####....
....####....
....####....
....####....
....####....
....####....
....####....
....####....
....####....
....####....
....####....
....####....
....#####...
############
.###########""",
    "2": """
......####..
....######..
....########
..##########
..####..####
..##....####
........####
........####
......####..
......####..
....####....
....####....
..####......
..####......
####........
####........
####......##
######....##
##########..
.#########..""",
    "3": """
....####..
..######..
..########
##########
##########
####..####
......####
......####
....####..
....####..
......####
......####
......####
......####
####..####
#####.####
##########
.#########
..######..
...#####..""",
    "4": """
..##....##..
####..####..
####..####..
####..####..
####..####..
####..####..
####..####..
####..####..
####..####..
####..####..
############
############
############
############
......####..
......####..
......####..
......####..
......####..
......####..""",
    "5": """
..########
##########
##########
##########
####......
##........
##........
##........
########..
########..
..########
..########
........##
........##
##......##
####....##
##########
.#########
..######..
...#####..""",
    "7": """
##########
##########
##########
##########
......####
......####
......####
......####
....####..
....####..
....####..
....####..
..####....
..####....
..####....
..####....
..####....
..####....
..####....
..####....""",
    "9": """
....####..
..######..
..########
####..####
#####.####
#####.####
#####.####
####..####
..########
...#######
......####
......####
......####
......####
####..####
####..####
##########
..########
..######..
....####..""",
}

SIZE = (10, 20)  # width, height every glyph is compared at
MIN_SCORE = 0.78  # share of matching pixels needed to accept a digit


def _to_array(text: str) -> np.ndarray:
    rows = [row for row in text.strip("\n").splitlines()]
    return np.array([[c == "#" for c in row] for row in rows], dtype=bool)


def _normalize(glyph: np.ndarray) -> np.ndarray:
    image = glyph.astype(np.uint8) * 255
    return cv2.resize(image, SIZE, interpolation=cv2.INTER_NEAREST) > 127


def _build_templates() -> dict[str, np.ndarray]:
    templates = {digit: _to_array(text) for digit, text in _TEMPLATES.items()}
    nine = templates["9"]
    templates["6"] = nine[::-1, ::-1]  # the 9 turned upside down
    loop = nine[:10]
    templates["8"] = np.vstack([loop, loop[::-1, ::-1]])  # the 9's loop above itself
    return {digit: _normalize(t) for digit, t in templates.items()}


TEMPLATES = _build_templates()


def remove_specks(pixels: np.ndarray) -> np.ndarray:
    """Drop small coloured specks (background showing at the box edge), keep the digits."""
    count, labels, stats, _ = cv2.connectedComponentsWithStats(pixels.astype(np.uint8), 8)
    if count <= 1:
        return pixels
    tallest = stats[1:, cv2.CC_STAT_HEIGHT].max()
    keep = [i for i in range(1, count) if stats[i, cv2.CC_STAT_HEIGHT] >= tallest * 0.4]
    return np.isin(labels, keep)


def split_glyphs(pixels: np.ndarray) -> list[np.ndarray]:
    """Cut the digit pixels into one tight box per digit, using empty columns between them."""
    pixels = remove_specks(pixels)
    if not pixels.any():
        return []
    ys, xs = np.nonzero(pixels)
    area = pixels[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    height = area.shape[0]
    glyphs, start = [], None
    for x, filled in enumerate([*area.any(axis=0), False]):
        if filled and start is None:
            start = x
        elif not filled and start is not None:
            glyph = area[:, start:x]
            rows = np.nonzero(glyph.any(axis=1))[0]
            if len(rows) >= height * 0.6:  # ignore specks shorter than a digit
                glyphs.append(glyph[rows.min() : rows.max() + 1])
            start = None
    return glyphs


def classify(glyph: np.ndarray) -> tuple[str, float]:
    """Best-matching digit and its score (share of matching pixels)."""
    sample = _normalize(glyph)
    scores = {digit: float((sample == t).mean()) for digit, t in TEMPLATES.items()}
    digit = max(scores, key=scores.get)
    return digit, scores[digit]


def read_number(pixels: np.ndarray) -> int | None:
    """Read the floor number from the digit pixels, or None if any digit is unclear."""
    glyphs = split_glyphs(pixels)
    if not 1 <= len(glyphs) <= 3:
        return None
    text = ""
    for glyph in glyphs:
        digit, score = classify(glyph)
        if score < MIN_SCORE:
            return None
        text += digit
    value = int(text)
    return value if 1 <= value <= 120 else None
