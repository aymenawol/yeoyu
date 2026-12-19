"""Vehicle queue on the approach that the crosswalk crosses.

Poisson arrivals split across lanes. On green, each lane's queue discharges
after a start-up delay, one vehicle per saturation headway (textbook
placeholders: 2 s and 2 s, labelled in DECISIONS.md). A vehicle that arrives
on green to an empty lane passes without delay. Yellow and red discharge
nothing.
"""

from __future__ import annotations

from collections import deque

import numpy as np

SPACING_M = 7.0      # queued vehicle spacing for drawing
EXIT_MPS = 10.0      # speed drawn for a vehicle leaving the stop line
EXIT_SHOW_S = 3.0


class Approach:
    def __init__(self, cfg: dict, duration_s: float, rng: np.random.Generator):
        self.lanes = int(cfg.get("lanes", 2))
        self.headway = float(cfg.get("headway_s", 2.0))
        self.startup = float(cfg.get("startup_s", 2.0))
        rate = float(cfg.get("rate_per_h", 600)) / 3600.0
        times: list[float] = []
        t = 0.0
        while rate > 0:
            t += float(rng.exponential(1.0 / rate))
            if t >= duration_s:
                break
            times.append(t)
        self.arrivals = [(round(x, 3), int(rng.integers(self.lanes))) for x in times]
        self.next_i = 0
        self.queues: list[deque] = [deque() for _ in range(self.lanes)]
        self.next_dep = [0.0] * self.lanes
        self.green_since: float | None = None
        self.delays: list[float] = []
        self.recent: deque = deque()   # (id, lane, departed_at) for drawing
        self.queue_max = 0
        self._id = 0

    @property
    def queued(self) -> int:
        return sum(len(q) for q in self.queues)

    def step(self, t: float, dt: float, green: bool) -> None:
        if green and self.green_since is None:
            self.green_since = t
            self.next_dep = [t + self.startup] * self.lanes
        elif not green:
            self.green_since = None
        end = t + dt
        while self.next_i < len(self.arrivals) and self.arrivals[self.next_i][0] < end:
            at, lane = self.arrivals[self.next_i]
            self.next_i += 1
            self._id += 1
            q = self.queues[lane]
            if green and not q and t >= self.green_since + self.startup:
                self.delays.append(0.0)
                self.recent.append((self._id, lane, at))
            else:
                q.append((self._id, at))
        if green:
            for lane, q in enumerate(self.queues):
                while q and self.next_dep[lane] < end:
                    dep = max(self.next_dep[lane], q[0][1])
                    vid, at = q.popleft()
                    self.delays.append(dep - at)
                    self.recent.append((vid, lane, dep))
                    self.next_dep[lane] = dep + self.headway
                if not q:
                    self.next_dep[lane] = max(self.next_dep[lane], end)
        while self.recent and self.recent[0][2] < t - EXIT_SHOW_S:
            self.recent.popleft()
        self.queue_max = max(self.queue_max, self.queued)

    def finish(self, t_end: float) -> None:
        """Vehicles still queued at the end are charged their wait so far."""
        for q in self.queues:
            for _, at in q:
                self.delays.append(t_end - at)

    def draw(self, t: float) -> list[dict]:
        out = []
        for lane, q in enumerate(self.queues):
            for i, (vid, _) in enumerate(q):
                out.append({"id": vid, "lane": lane, "pos_m": -(2.0 + SPACING_M * i), "speed_mps": 0.0})
        for vid, lane, dep in self.recent:
            if dep <= t:
                out.append({"id": vid, "lane": lane, "pos_m": round(EXIT_MPS * (t - dep), 2),
                            "speed_mps": EXIT_MPS})
        return out
