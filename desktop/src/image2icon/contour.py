"""Sub-pixel closed loops from a soft field (alpha or region membership) by marching squares."""
from __future__ import annotations

import numpy as np
from skimage import measure


def area(loop: np.ndarray) -> float:
    """Signed shoelace area; positive for clockwise loops on screen (y down)."""
    x, y = loop[:, 0], loop[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y))


def loops(field: np.ndarray, level: float = 0.5, min_area: float = 4.0) -> list[np.ndarray]:
    """Closed loops (N, 2) as (x, y) in pixel-edge coordinates: pixel i spans [i, i+1].

    `field` is float in 0..1 (1 = inside). It is padded so loops touching the border close.
    Loops smaller than `min_area` px^2 are dropped.
    """
    out = []
    for c in measure.find_contours(np.pad(field.astype(float), 1), level, fully_connected="high"):
        xy = np.c_[c[:, 1], c[:, 0]] - 0.5  # (row, col) -> (x, y); undo the pad, move to pixel edges
        if np.allclose(xy[0], xy[-1]):
            xy = xy[:-1]
        if len(xy) >= 3 and abs(area(xy)) >= min_area:
            out.append(xy)
    return out
