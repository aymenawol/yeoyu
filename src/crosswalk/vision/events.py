"""Will each person on the crosswalk make it before the walk time runs out?

time needed = remaining distance to the curb they are heading for
              / max(smoothed speed, speed floor)
time left   = seconds until the pedestrian phase ends, from the site's signal timeline

Direction comes from the person's along-crosswalk velocity; a person standing
still is assumed to head for the nearer curb's opposite side (the far curb).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Verdict:
    remaining_m: float
    needed_s: float
    left_s: float | None
    makes_it: bool | None   # None when the signal is not in a walk phase


def ped_phase_left(t: float, timeline: list[dict]) -> float | None:
    """Seconds of WALK + CLEARANCE left at t, or None outside the pedestrian phase.

    ``timeline`` entries: {start_s, phase} in time order; the clip loops if
    ``timeline`` ends with phase LOOP at the cycle length.
    """
    if not timeline:
        return None
    if timeline[-1]["phase"] == "LOOP":
        t = t % timeline[-1]["start_s"]
        timeline = timeline[:-1]
    current = None
    for k, e in enumerate(timeline):
        if e["start_s"] <= t:
            current = k
    if current is None or timeline[current]["phase"] not in ("WALK", "CLEARANCE"):
        return None
    end = None
    for e in timeline[current + 1:]:
        if e["phase"] not in ("WALK", "CLEARANCE"):
            end = e["start_s"]
            break
    return None if end is None else max(0.0, end - t)


def verdict(gy: float, vy: float, speed: float, length_m: float, left_s: float | None,
            speed_floor: float = 0.3) -> Verdict:
    """gy: distance from the near curb (m); vy: along-crosswalk velocity (m/s, + toward far curb)."""
    gy = min(max(gy, 0.0), length_m)
    remaining = (length_m - gy) if vy >= 0 else gy
    needed = remaining / max(speed, speed_floor)
    makes = None if left_s is None else needed <= left_s
    return Verdict(remaining, needed, left_s, makes)
