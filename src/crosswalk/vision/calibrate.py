"""Pixel -> ground-metre homography from the four crosswalk corners in a site file.

The crosswalk corners are given in pixels in order near-left, near-right,
far-right, far-left. In ground metres the crosswalk is the rectangle
x in [0, width_m] (across the strip), y in [0, length_m] (from the near curb
to the far curb), so y is the distance walked from the near curb.
"""

from __future__ import annotations

import numpy as np


def homography(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """3x3 H with dst ~ H @ src, from four point pairs (direct linear transform)."""
    src, dst = np.asarray(src, float), np.asarray(dst, float)
    if src.shape != (4, 2) or dst.shape != (4, 2):
        raise ValueError("need exactly four point pairs")
    rows = []
    for (x, y), (u, v) in zip(src, dst):
        rows.append([-x, -y, -1, 0, 0, 0, u * x, u * y, u])
        rows.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
    _, _, vt = np.linalg.svd(np.array(rows))
    h = vt[-1].reshape(3, 3)
    return h / h[2, 2]


def apply(h: np.ndarray, pts) -> np.ndarray:
    pts = np.atleast_2d(np.asarray(pts, float))
    p = np.hstack([pts, np.ones((len(pts), 1))]) @ h.T
    return p[:, :2] / p[:, 2:3]


def crosswalk_homography(corners_px, width_m: float, length_m: float) -> tuple[np.ndarray, np.ndarray]:
    """(pixel->ground, ground->pixel) for a crosswalk rectangle."""
    ground = np.array([[0, 0], [width_m, 0], [width_m, length_m], [0, length_m]], float)
    return homography(corners_px, ground), homography(ground, corners_px)
