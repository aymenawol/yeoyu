"""One crosswalk: pedestrians on both kerbs, the vehicle approach, and sensing.

Ground truth lives here. Controllers see an Observation: ground truth for the
button and fixed controllers, and a noisy camera view (missed detections,
position and speed error, outages) for camera-driven controllers.
"""

from __future__ import annotations

import numpy as np

from crosswalk.sim.pedestrians import KINDS, Arrival, _person
from crosswalk.sim.vehicles import Approach
from crosswalk.types import Observation, PedState, Phase

WALKING = (Phase.WALK,)
LATE_MIN_SHARE = 0.5   # assumption: late entrants need the countdown to show half their crossing time


class Ped:
    __slots__ = ("id", "a", "zone", "pos", "to_kerb", "kerb_t", "step_t", "done_t", "react_left",
                 "late_decided", "stranded", "served_t")

    def __init__(self, pid: int, a: Arrival, approach_m: float):
        self.id = pid
        self.a = a
        self.zone = "approach"
        self.pos = 0.0
        self.to_kerb = approach_m
        self.kerb_t: float | None = None
        self.step_t: float | None = None
        self.done_t: float | None = None
        self.react_left = 0.0
        self.late_decided = False
        self.stranded = False
        self.served_t: float | None = None   # when WALK first showed while this person waited


class World:
    def __init__(self, scenario: dict, seed: int, arrivals: list[Arrival]):
        self.L = float(scenario["length_m"])
        self.approach_m = float(scenario.get("approach_m", 8.0))
        self.arrivals = arrivals
        self.next_a = 0
        self.peds: list[Ped] = []
        self.finished: list[Ped] = []
        self.vehicles = Approach(scenario["vehicles"], float(scenario["duration_s"]),
                                 np.random.default_rng([seed, 2]))
        s = scenario.get("sensing", {})
        self.miss = float(s.get("miss_prob", 0.0))
        self.pos_sd = float(s.get("pos_sd_m", 0.0))
        self.speed_sd = float(s.get("speed_sd_mps", 0.0))
        self.outages = [(float(o["start_s"]), float(o["end_s"])) for o in s.get("outages", [])]
        self.emergencies = [(float(e["start_s"]), float(e["end_s"])) for e in scenario.get("emergencies", [])]
        self.sense_rng = np.random.default_rng([seed, 3])
        self.bias_rng = np.random.default_rng([seed, 4])
        self.bias: dict[int, float] = {}
        self.phase = Phase.VEH_GREEN
        self._pid = 0

    # ------------------------------------------------------------ observation
    def emergency(self, t: float) -> bool:
        return any(a <= t < b for a, b in self.emergencies)

    def _state(self, p: Ped, t: float) -> PedState:
        zone = p.zone
        if zone == "waiting":
            zone = "waiting_near" if p.a.side == 0 else "waiting_far"
        speed = p.a.speed if p.zone in ("approach", "crosswalk") else 0.0
        wait = (t - p.kerb_t) if (p.kerb_t is not None and p.step_t is None) else 0.0
        return PedState(id=p.id, zone=zone, pos_m=p.pos, lat_m=p.a.lat, speed_mps=speed, wait_s=wait,
                        kind=p.a.kind)

    def observe(self, t: float, camera: bool) -> Observation:
        emergency = self.emergency(t)
        queue = self.vehicles.queued
        if not camera:
            peds = tuple(self._state(p, t) for p in self.peds if p.zone != "done")
            return Observation(t=t, peds=peds, veh_queue=queue, detection_health=1.0, emergency=emergency)
        if any(a <= t < b for a, b in self.outages):
            return Observation(t=t, peds=(), veh_queue=queue, detection_health=0.0, emergency=emergency)
        rng = self.sense_rng
        seen = []
        for p in self.peds:
            if p.zone == "done" or rng.random() < self.miss:
                continue
            s = self._state(p, t)
            if self.pos_sd or self.speed_sd:
                pos = s.pos_m + rng.normal(0.0, self.pos_sd) if s.zone == "crosswalk" else s.pos_m
                spd = s.speed_mps + self._speed_bias(p) if s.speed_mps > 0 else 0.0
                s = PedState(id=s.id, zone=s.zone, pos_m=float(min(max(pos, 0.0), self.L)), lat_m=s.lat_m,
                             speed_mps=float(max(spd, 0.0)), wait_s=s.wait_s, kind=s.kind)
            seen.append(s)
        health = float(np.clip(1.0 - self.miss + rng.normal(0.0, 0.02), 0.0, 1.0))
        return Observation(t=t, peds=tuple(seen), veh_queue=queue, detection_health=health,
                           emergency=emergency)

    def _speed_bias(self, p: Ped) -> float:
        """Smoothed-speed error: one steady bias per person, as a tracker's 1 s average would give."""
        b = self.bias.get(p.id)
        if b is None:
            b = self.bias[p.id] = float(self.bias_rng.normal(0.0, self.speed_sd))
        return b

    # ------------------------------------------------------------ dynamics
    def step(self, t: float, dt: float, phase: Phase, new_phase: bool, spawn: bool = True,
             time_left: float = 0.0) -> list[Ped]:
        """Advance pedestrians and vehicles over [t, t + dt). Returns people stranded at this tick.

        A late entrant steps off during the flashing clearance only while the
        countdown shows at least half the time they need to cross.
        """
        self.phase = phase
        end = t + dt
        stranded: list[Ped] = []
        if new_phase and phase is Phase.VEH_GREEN:
            for p in self.peds:
                if p.zone == "crosswalk" and not p.stranded:
                    p.stranded = True
                    stranded.append(p)
        if new_phase and phase is Phase.WALK:
            for p in self.peds:
                if p.zone == "waiting":
                    p.react_left = p.a.react
                    if p.served_t is None:
                        p.served_t = t
                    p.late_decided = False
        if new_phase and phase is Phase.CLEARANCE:
            for p in self.peds:
                p.late_decided = False

        keep = []
        for p in self.peds:
            z = p.zone
            if z == "done":
                self.finished.append(p)
                continue
            if z == "approach":
                p.to_kerb -= p.a.speed * dt
                if p.to_kerb <= 0:
                    p.zone = "waiting"
                    p.kerb_t = end + p.to_kerb / p.a.speed
                    p.react_left = dt if phase in WALKING else p.a.react
                    if phase in WALKING:
                        p.served_t = p.kerb_t
            elif z == "waiting":
                if phase is Phase.WALK:
                    p.react_left -= dt
                    if p.react_left <= 1e-9:
                        self._step_off(p, end)
                elif phase is Phase.CLEARANCE:
                    p.react_left -= dt
                    if p.react_left <= 1e-9 and not p.late_decided:
                        p.late_decided = True
                        if (p.a.late_u < KINDS[p.a.kind]["late_prob"]
                                and time_left >= LATE_MIN_SHARE * self.L / p.a.speed):
                            self._step_off(p, end)
            elif z == "crosswalk":
                p.pos += p.a.speed * dt
                if p.pos >= self.L:
                    p.pos = self.L
                    p.zone = "done"
                    p.done_t = end
            keep.append(p)
        self.peds = keep

        while spawn and self.next_a < len(self.arrivals) and self.arrivals[self.next_a].t < end:
            self._pid += 1
            self.peds.append(Ped(self._pid, self.arrivals[self.next_a], self.approach_m))
            self.next_a += 1

        self.vehicles.step(t, dt, phase is Phase.VEH_GREEN)
        return stranded

    def inject(self, t: float, kind: str, side: int, speed: float | None = None, count: int = 1,
               rng: np.random.Generator | None = None) -> list[int]:
        """Add people at the start of the approach right now (live demo hook). Returns their ids.

        Controllers are untouched: injected people are observed like anyone else.
        """
        rng = rng or np.random.default_rng()
        ids = []
        slowest = None
        members = []
        for _ in range(count):
            spd, react, u = _person(rng, kind)
            members.append((spd if speed is None else speed, react, u))
            slowest = members[-1][0] if slowest is None else min(slowest, members[-1][0])
        for i, (spd, react, u) in enumerate(members):
            a = Arrival(round(t + 0.3 * i, 3), side, kind, slowest if count > 1 else spd, react, u,
                        float(rng.uniform(-1.4, 1.4)))
            self._pid += 1
            self.peds.append(Ped(self._pid, a, self.approach_m))
            ids.append(self._pid)
        return ids

    @staticmethod
    def _step_off(p: Ped, t: float) -> None:
        p.zone = "crosswalk"
        p.step_t = t

    def all_done(self) -> bool:
        return self.next_a >= len(self.arrivals) and not any(p.zone != "done" for p in self.peds)

    def draw_peds(self, t: float) -> list[dict]:
        out = []
        for p in self.peds:
            s = self._state(p, t)
            out.append({"id": s.id, "zone": s.zone, "pos_m": round(s.pos_m, 2), "lat_m": round(s.lat_m, 2),
                        "speed_mps": round(s.speed_mps, 2), "kind": s.kind})
        return out
