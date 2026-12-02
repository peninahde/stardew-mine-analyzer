"""Synthetic HUD frames for tests (no game images are stored in the repo)."""

import numpy as np

from mine_analyzer import hud

WIDTH, HEIGHT = 1280, 890


def make_frame(health: float = 1.0, energy: float = 1.0, with_hud: bool = True) -> np.ndarray:
    frame = np.full((HEIGHT, WIDTH, 3), 60, np.uint8)  # plain play area
    if not with_hud:
        return frame
    face = hud.CLOCK_FACE_BGR.astype(np.uint8)
    frame[29:58, 982:1096] = face  # date box
    frame[29:58, 1115:1255] = face  # time box
    frame[6:50, 69:118] = hud.FLOOR_BOX_BGR.astype(np.uint8)  # floor box
    for x, fraction in ((1210, health), (1245, energy)):
        top, bottom = 748, 880
        frame[top - 4 : bottom + 4, x - 4 : x + 20] = (20, 90, 200)  # orange frame
        frame[top:bottom, x : x + 16] = (102, 172, 230)  # tan empty part
        filled = int(round((bottom - top) * fraction))
        frame[bottom - filled : bottom, x : x + 16] = (0, 220, 0)  # green fill
    return frame
