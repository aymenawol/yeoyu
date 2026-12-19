"""Step-by-step simulation for the live 3D view (sim3d/).

LiveSim runs the same World and controller as sim.runner, one tick at a
time, and returns each tick as a dict: the event-log tick fields plus what a
3D view needs (each person's kerb side and distance to the kerb, the
controller's extension use, and the events of that tick). LiveSession steps
several controllers in lockstep on the same seed, so a side-by-side view shows
the same people under each controller, and a live drop-in reaches all of them.
"""

from __future__ import annotations

import copy

import numpy as np

from crosswalk.controller import get_controller, ped_time_s
from crosswalk.sim import profile_for, scenario
from crosswalk.sim.pedestrians import arrivals as make_arrivals
from crosswalk.sim.runner import _events_from
from crosswalk.sim.world import World
from crosswalk.types import Phase

LIVE_DURATION_S = 7200.0
INJECT = {   # drop-in menu: sim kind, speed (m/s, None = sampled), people
    "slow_walker": ("older", 0.6, 1),
    "wheelchair": ("mobility_aid", 0.7, 1),
    "child": ("child", None, 1),
    "group": ("group", None, 4),
    "adult": ("adult", None, 1),
}


class LiveSim:
    def __init__(self, scenario_name: str, controller: str, profile: str = "KR", seed: int = 1):
        sc = scenario(scenario_name)
        sc["duration_s"] = max(float(sc["duration_s"]), LIVE_DURATION_S)
        self.sc = sc
        self.dt = float(sc.get("dt", 0.1))
        self.L = float(sc["length_m"])
        self.profile = profile_for(profile, sc)
        self.world = World(sc, seed, make_arrivals(sc["peds"], sc["duration_s"], np.random.default_rng([seed, 1])))
        self.ctrl = get_controller(controller)
        self.ctrl.reset(self.profile, self.L)
        self.camera = bool(getattr(self.ctrl, "uses_camera", False))
        self.n = 0
        self.prev_phase: Phase | None = None
        self.prev_left = 0.0
        self.prev_ext = 0.0
        self.meta = {"scenario": scenario_name, "controller": controller, "profile": profile, "seed": seed,
                     "crossing_length_m": self.L, "dt": self.dt}
        walk, clear = ped_time_s(self.profile, self.L)
        self.meta.update({"walk_s": walk, "clear_s": clear, "ext_max_s": float(self.profile["ext_max_s"]),
                          "approach_m": self.world.approach_m})

    @property
    def t(self) -> float:
        return round(self.n * self.dt, 6)

    def inject(self, kind: str, side: int, rng: np.random.Generator) -> list[int]:
        sim_kind, speed, count = INJECT[kind]
        return self.world.inject(self.t, sim_kind, side, speed, count, rng)

    def step(self) -> dict:
        t, dt, w = self.t, self.dt, self.world
        cmd = self.ctrl.step(w.observe(t, self.camera), dt)
        phase = cmd.phase
        new = phase is not self.prev_phase
        early = 0.0
        if new and self.prev_phase in (Phase.WALK, Phase.CLEARANCE) and "early_return" in cmd.reason:
            early = max(self.prev_left - dt, 0.0)
        events = _events_from(cmd, t, self.prev_ext if cmd.extension_used_s >= self.prev_ext else 0.0, early) \
            if cmd.reason else []
        stranded = w.step(t, dt, phase, new, spawn=t < self.sc["duration_s"], time_left=cmd.time_left_s)
        for p in stranded:
            events.append({"t": round(t, 2), "kind": "stranded", "reason": f"ped {p.id} still in the crosswalk"})
        peds = []
        for p in w.peds:
            z = p.zone
            peds.append({"id": p.id, "zone": ("waiting_near" if p.a.side == 0 else "waiting_far") if z == "waiting" else z,
                         "pos_m": round(p.pos, 3), "lat_m": round(p.a.lat, 2),
                         "speed_mps": round(p.a.speed if z in ("approach", "crosswalk") else 0.0, 3),
                         "kind": p.a.kind, "side": p.a.side, "to_kerb_m": round(max(p.to_kerb, 0.0), 3)})
        tick = {"t": round(t, 2), "phase": phase.value, "time_left_s": round(cmd.time_left_s, 2),
                "ext_used_s": round(cmd.extension_used_s, 2), "veh_queue": w.vehicles.queued,
                "peds": peds, "vehicles": w.vehicles.draw(t), "events": events}
        self.prev_phase, self.prev_left, self.prev_ext = phase, cmd.time_left_s, cmd.extension_used_s
        self.n += 1
        return tick


class LiveSession:
    """Several controllers on the same people, stepped together."""

    def __init__(self, scenario_name: str, controllers: list[str], profile: str = "KR", seed: int = 1):
        self.sims = [LiveSim(scenario_name, c, profile, seed) for c in controllers]
        self.seed = seed
        self.n_injected = 0
        # The view plays a second or two behind the simulator. Snapshots every SNAP_TICKS let a
        # drop-in rewind to the moment on screen, so the person appears at once.
        self._snaps: list[tuple[float, list[LiveSim]]] = []

    SNAP_TICKS = 10
    MAX_SNAPS = 30

    def _copy(self, sims: list[LiveSim]) -> list[LiveSim]:
        # Pre-drawn arrival lists never change while stepping: share them instead of copying.
        memo = {}
        for s in sims:
            memo[id(s.world.arrivals)] = s.world.arrivals
            memo[id(s.world.vehicles.arrivals)] = s.world.vehicles.arrivals
        return copy.deepcopy(sims, memo)

    def _snap(self) -> None:
        self._snaps.append((self.t, self._copy(self.sims)))
        del self._snaps[:-self.MAX_SNAPS]

    def rewind(self, at: float) -> bool:
        """Go back to the tick at time `at` (stepping on from the nearest snapshot before it).
        Ticks re-run this way come out the same as before. False when `at` is too far back."""
        if at >= self.t:
            return False
        base = [snap for snap in self._snaps if snap[0] <= at + 1e-9]
        if not base:
            return False
        t0, sims = base[-1]
        self._snaps = [snap for snap in self._snaps if snap[0] <= t0]
        self.sims = self._copy(sims)
        while self.t < at - 1e-9:
            for s in self.sims:
                s.step()
        return True

    @property
    def t(self) -> float:
        return self.sims[0].t

    def inject(self, kind: str, side: int, at: float | None = None) -> list[int]:
        """Add people now, or at time `at` if the view is behind (the simulator rewinds to it)."""
        if at is not None:
            self.rewind(at)
        self.n_injected += 1
        ids = []
        for s in self.sims:   # same draw for every controller, so everyone sees the same person
            ids = s.inject(kind, side, np.random.default_rng([self.seed, 99, self.n_injected]))
        # A later rewind must never go back past this drop-in and lose it.
        self._snaps = []
        self._snap()
        return ids

    def step_until(self, until: float, max_ticks: int = 600) -> list[list[dict]]:
        out = []
        while self.t < until and len(out) < max_ticks:
            if self.sims[0].n % self.SNAP_TICKS == 0 and (not self._snaps or self._snaps[-1][0] < self.t):
                self._snap()
            out.append([s.step() for s in self.sims])
        return out
