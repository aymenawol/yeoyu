"""Dataset-agnostic crosswalk geometry, zones and crossing extraction.

A crosswalk is a strip from curb end ``a`` to curb end ``b`` (metres, ground
frame) with a width. A point is described by ``s`` (distance along a->b from
``a``) and ``lat`` (signed offset from the centre line). Zones follow the
contract (PedState.zone):

- ``crosswalk``: 0 <= s <= L and |lat| <= width/2 + lat_margin_m
- ``waiting_near`` / ``waiting_far``: within ``wait_depth_m`` beyond end a / b,
  close to the centre line
- ``approach``: a further ``approach_depth_m`` beyond the waiting area
- ``done``: after a completed crossing, while still near the destination end

Side ``a`` is "near" and side ``b`` is "far". ``pos_m`` is the distance a
pedestrian has walked from the end they started at, so it runs 0..L in both
directions.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class ZoneRules:
    lat_margin_m: float = 1.0      # extra width either side of the painted strip
    wait_depth_m: float = 4.0      # waiting area depth beyond each curb end
    wait_half_width_m: float = 3.0 # waiting area half-width beyond the strip half-width
    approach_depth_m: float = 8.0  # approach area depth beyond the waiting area
    end_fraction: float = 0.25     # a crossing starts within this fraction of one end
    max_gap_s: float = 1.0         # gaps up to this inside the crosswalk are stitched


@dataclass(frozen=True)
class Crosswalk:
    name: str
    a: tuple[float, float]
    b: tuple[float, float]
    width_m: float
    walk_light: int | None = None   # light whose green means pedestrians may cross
    veh_light: int | None = None    # light for the traffic that crosses the crosswalk
    rules: ZoneRules = field(default_factory=ZoneRules)

    @property
    def length_m(self) -> float:
        return float(np.hypot(self.b[0] - self.a[0], self.b[1] - self.a[1]))

    @property
    def axis(self) -> np.ndarray:
        d = np.array(self.b) - np.array(self.a)
        return d / np.linalg.norm(d)

    @property
    def normal(self) -> np.ndarray:
        u = self.axis
        return np.array([-u[1], u[0]])

    def project(self, x, y) -> tuple[np.ndarray, np.ndarray]:
        """Return (s, lat) for ground points."""
        dx = np.asarray(x, float) - self.a[0]
        dy = np.asarray(y, float) - self.a[1]
        u, n = self.axis, self.normal
        return dx * u[0] + dy * u[1], dx * n[0] + dy * n[1]

    def zone_codes(self, s: np.ndarray, lat: np.ndarray) -> np.ndarray:
        """Spatial zone per point: 'crosswalk', 'wait_a', 'wait_b', 'appr_a', 'appr_b' or ''."""
        r, L, hw = self.rules, self.length_m, self.width_m / 2
        out = np.full(s.shape, "", dtype=object)
        in_strip = np.abs(lat) <= hw + r.lat_margin_m
        near_line = np.abs(lat) <= hw + r.wait_half_width_m
        out[(s < 0) & (s >= -r.approach_depth_m - r.wait_depth_m) & near_line] = "appr_a"
        out[(s > L) & (s <= L + r.approach_depth_m + r.wait_depth_m) & near_line] = "appr_b"
        out[(s < 0) & (s >= -r.wait_depth_m) & near_line] = "wait_a"
        out[(s > L) & (s <= L + r.wait_depth_m) & near_line] = "wait_b"
        out[(s >= 0) & (s <= L) & in_strip] = "crosswalk"
        return out


def _runs(mask: np.ndarray, t: np.ndarray, max_gap_s: float) -> list[tuple[int, int]]:
    """Index ranges [i, j] of True runs, joining runs separated by <= max_gap_s."""
    idx = np.flatnonzero(mask)
    if idx.size == 0:
        return []
    runs, start, prev = [], idx[0], idx[0]
    for i in idx[1:]:
        if t[i] - t[prev] > max_gap_s + 1e-6:
            runs.append((start, prev))
            start = i
        prev = i
    runs.append((start, prev))
    return runs


def extract_crossings(track: pd.DataFrame, cw: Crosswalk) -> list[dict]:
    """Completed crossings of one pedestrian track over one crosswalk.

    ``track`` has columns t (s), x, y (m), sorted by t. A crossing is a run of
    samples inside the crosswalk that starts within ``end_fraction`` of one end
    and finishes within ``end_fraction`` of the other. Speed is the distance
    along the crosswalk between the first and last sample inside, over the
    time between them.
    """
    t = track["t"].to_numpy(float)
    s, lat = cw.project(track["x"].to_numpy(), track["y"].to_numpy())
    zones = cw.zone_codes(s, lat)
    L, f = cw.length_m, cw.rules.end_fraction
    out = []
    for i, j in _runs(zones == "crosswalk", t, cw.rules.max_gap_s):
        s0, s1 = s[i], s[j]
        if s0 <= f * L and s1 >= (1 - f) * L:
            direction = "a_to_b"
        elif s0 >= (1 - f) * L and s1 <= f * L:
            direction = "b_to_a"
        else:
            continue
        dur = t[j] - t[i]
        if dur <= 0:
            continue
        xy = track[["x", "y"]].to_numpy(float)[i:j + 1]
        path = float(np.sum(np.hypot(*np.diff(xy, axis=0).T))) if j > i else 0.0
        out.append({
            "crosswalk": cw.name, "direction": direction,
            "t_enter_s": t[i], "t_exit_s": t[j], "duration_s": dur,
            "s_enter_m": s0, "s_exit_m": s1, "distance_m": abs(s1 - s0),
            "speed_mps": abs(s1 - s0) / dur, "path_m": path, "path_speed_mps": path / dur,
            "length_m": L,
        })
    return out


def ped_states(track: pd.DataFrame, cw: Crosswalk) -> pd.DataFrame:
    """Per-sample contract zones for one pedestrian track over one crosswalk.

    Returns rows with t, zone, pos_m, lat_m, speed_mps, wait_s for samples where
    the pedestrian is in one of this crosswalk's zones; other samples are dropped.
    ``track`` needs t, x, y and speed_mps.
    """
    t = track["t"].to_numpy(float)
    s, lat = cw.project(track["x"].to_numpy(), track["y"].to_numpy())
    zones = cw.zone_codes(s, lat)
    L = cw.length_m
    origin = None          # 'a' or 'b': the end the current crossing started from
    done_side = None       # destination end after a completed crossing
    wait_start = None
    rows = []
    for k in range(len(t)):
        z = zones[k]
        if z == "":
            origin = done_side = wait_start = None
            continue
        if z == "crosswalk":
            if origin is None:
                origin = "a" if s[k] < L / 2 else "b"
            wait_start = None
            done_side = None
            pos = s[k] if origin == "a" else L - s[k]
            # crossing finished once within the last 5% of the walk
            rows.append((t[k], "crosswalk", float(np.clip(pos, 0, L)), lat[k], 0.0))
            if pos >= 0.95 * L:
                done_side = "b" if origin == "a" else "a"
            continue
        side = z[-1]
        if done_side is not None and side == done_side:
            rows.append((t[k], "done", L, lat[k], 0.0))
            continue
        if origin is not None and side != origin and done_side is None:
            # left the strip on the far end without reaching 95%: treat as done
            done_side = side
            rows.append((t[k], "done", L, lat[k], 0.0))
            continue
        origin = side
        done_side = None
        if z.startswith("wait"):
            wait_start = t[k] if wait_start is None else wait_start
            zone = "waiting_near" if side == "a" else "waiting_far"
            rows.append((t[k], zone, 0.0, lat[k], t[k] - wait_start))
        else:
            wait_start = None
            rows.append((t[k], "approach", 0.0, lat[k], 0.0))
    df = pd.DataFrame(rows, columns=["t", "zone", "pos_m", "lat_m", "wait_s"])
    if df.empty:
        return df.assign(speed_mps=[])
    speed = pd.Series(track["speed_mps"].to_numpy(float), index=t)
    df["speed_mps"] = speed.loc[df["t"]].to_numpy()
    return df
