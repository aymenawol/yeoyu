"""Pedestrian types and arrivals.

Speeds (m/s, normal, clipped to 0.4..2.0): adults about 1.3 mean; older adults
mean 1.0, sd 0.15, which puts their 15th percentile at 0.85 (docs/plan.md);
mobility aid mean 0.75, close to the plan's 0.73. Reaction time is the delay
between WALK starting and stepping off. late_prob is the chance a person steps
off during the flashing clearance instead of waiting. All values are labelled
assumptions in DECISIONS.md and live here so a sweep can change them.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

KINDS: dict[str, dict[str, float]] = {
    "adult":        {"speed": 1.30, "speed_sd": 0.20, "react": 1.0, "react_sd": 0.5, "late_prob": 0.10},
    "older":        {"speed": 1.00, "speed_sd": 0.15, "react": 1.5, "react_sd": 0.5, "late_prob": 0.03},
    "mobility_aid": {"speed": 0.75, "speed_sd": 0.10, "react": 2.0, "react_sd": 0.7, "late_prob": 0.00},
    "child":        {"speed": 1.10, "speed_sd": 0.20, "react": 1.0, "react_sd": 0.5, "late_prob": 0.10},
    "group":        {"speed": 1.10, "speed_sd": 0.15, "react": 1.5, "react_sd": 0.7, "late_prob": 0.25},
    "distracted":   {"speed": 1.10, "speed_sd": 0.25, "react": 3.0, "react_sd": 1.5, "late_prob": 0.35},
}
SPEED_MIN, SPEED_MAX = 0.4, 2.0
GROUP_SIZE = (2, 6)  # tourist groups arrive together and walk at their slowest member's speed


@dataclass(frozen=True)
class Arrival:
    t: float
    side: int          # 0 near kerb, 1 far kerb
    kind: str
    speed: float
    react: float
    late_u: float      # uniform draw compared with late_prob; fixed per person
    lat: float         # sideways offset for drawing


def _person(rng: np.random.Generator, kind: str) -> tuple[float, float, float]:
    k = KINDS[kind]
    speed = float(np.clip(rng.normal(k["speed"], k["speed_sd"]), SPEED_MIN, SPEED_MAX))
    react = float(max(0.0, rng.normal(k["react"], k["react_sd"])))
    return speed, react, float(rng.random())


def arrivals(streams: list[dict], duration_s: float, rng: np.random.Generator) -> list[Arrival]:
    """Poisson arrivals on both kerbs for each stream {rate_per_h, mix, start_s?, end_s?}."""
    out: list[Arrival] = []
    for st in streams:
        start, end = float(st.get("start_s", 0.0)), float(st.get("end_s", duration_s))
        kinds = list(st["mix"])
        probs = np.array([st["mix"][k] for k in kinds], dtype=float)
        probs /= probs.sum()
        # "group" arrivals come as clusters, so the cluster rate is lower than the people rate.
        mean_group = (GROUP_SIZE[0] + GROUP_SIZE[1]) / 2
        p_group = probs[kinds.index("group")] if "group" in kinds else 0.0
        people_per_event = 1 + p_group * (mean_group - 1)
        rate = float(st["rate_per_h"]) / 3600.0 / people_per_event
        if rate <= 0:
            continue
        t = start
        while True:
            t += float(rng.exponential(1.0 / rate))
            if t >= end:
                break
            kind = kinds[int(rng.choice(len(kinds), p=probs))]
            side = int(rng.integers(2))
            if kind == "group":
                n = int(rng.integers(GROUP_SIZE[0], GROUP_SIZE[1] + 1))
                members = [_person(rng, kind) for _ in range(n)]
                slowest = min(m[0] for m in members)
                for i, (_, react, u) in enumerate(members):
                    out.append(Arrival(round(t + 0.3 * i, 3), side, kind, slowest, react, u,
                                       float(rng.uniform(-1.5, 1.5))))
            else:
                speed, react, u = _person(rng, kind)
                out.append(Arrival(round(t, 3), side, kind, speed, react, u, float(rng.uniform(-1.5, 1.5))))
    out.sort(key=lambda a: a.t)
    return out
