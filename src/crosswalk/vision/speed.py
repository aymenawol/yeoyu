"""Ground positions and smoothed speeds from tracker boxes (plan, Vision pipeline steps 3-4).

Each box's bottom-centre (the feet) goes through the homography to metres.
Positions get a 0.5 s rolling median; speed is displacement over a 1 s window;
tracks shorter than 2 s are dropped.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from crosswalk.vision.calibrate import apply


def to_ground(boxes: pd.DataFrame, h: np.ndarray) -> np.ndarray:
    """Feet points (bottom-centre) to metres. ``h`` is one 3x3 matrix, or one per frame (N, 3, 3)."""
    feet = np.column_stack([(boxes["x1"] + boxes["x2"]) / 2, boxes["y2"]]).astype(float)
    if len(boxes) == 0:
        return np.empty((0, 2))
    if h.ndim == 2:
        return apply(h, feet)
    out = np.empty_like(feet)
    frames = boxes["frame"].to_numpy()
    for f in np.unique(frames):
        idx = frames == f
        out[idx] = apply(h[f], feet[idx])
    return out


def ground_tracks(boxes: pd.DataFrame, h_px2m: np.ndarray, fps: float, median_s: float = 0.5,
                  speed_window_s: float = 1.0, min_track_s: float = 2.0) -> pd.DataFrame:
    """``boxes`` has frame, track_id, cls, x1, y1, x2, y2. Adds t, gx, gy (m) and speed_mps.

    ``h_px2m`` is a 3x3 pixel->metre homography, or one per frame for a moving camera.
    """
    df = boxes.copy()
    df["t"] = df["frame"] / fps
    g = to_ground(df, h_px2m)
    df["gx_raw"], df["gy_raw"] = g[:, 0], g[:, 1]
    df = df.sort_values(["track_id", "frame"])
    n_med = max(1, int(round(median_s * fps)))
    n_win = max(1, int(round(speed_window_s * fps)))
    out = []
    for _, tr in df.groupby("track_id", sort=False):
        if tr["t"].iloc[-1] - tr["t"].iloc[0] < min_track_s:
            continue
        tr = tr.copy()
        tr["gx"] = tr["gx_raw"].rolling(n_med, center=True, min_periods=1).median()
        tr["gy"] = tr["gy_raw"].rolling(n_med, center=True, min_periods=1).median()
        # Speed only from full median windows: a shrunken window at either end of a track
        # lags the walker and would understate speed there. Ends take the nearest full value.
        fx = tr["gx_raw"].rolling(n_med, center=True, min_periods=n_med).median()
        fy = tr["gy_raw"].rolling(n_med, center=True, min_periods=n_med).median()
        dx, dy, dt = fx.diff(n_win), fy.diff(n_win), tr["t"].diff(n_win)
        tr["speed_mps"] = (np.hypot(dx, dy) / dt).bfill().ffill().fillna(0.0)
        tr["vy_mps"] = (dy / dt).bfill().ffill().fillna(0.0)
        out.append(tr)
    if not out:
        return df.iloc[0:0].assign(gx=[], gy=[], speed_mps=[], vy_mps=[])
    return pd.concat(out).sort_values(["frame", "track_id"]).reset_index(drop=True)
