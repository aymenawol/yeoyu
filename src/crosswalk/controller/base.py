"""One rule-based signal state machine; the five controllers are configurations of it.

Phase cycle: VEH_GREEN -> VEH_YELLOW -> ALL_RED -> WALK -> CLEARANCE -> BUFFER -> VEH_GREEN.
Yellow, all-red and buffer are never adapted. Rules are numbered as in
docs/plan.md, Signal control logic.

Timing convention (same as the test stub): the first step returns the initial
state; every later step first counts down by dt, then changes phase when the
time left reaches zero. A WALK of 7 s therefore shows 7.0, 6.9, ... 0.1.

The controller imports nothing from sim, data or vision.
"""

from __future__ import annotations

import math

from crosswalk.types import Observation, Phase, SignalCommand

EPS = 1e-6
WAITING = ("waiting_near", "waiting_far")
SLOW_KINDS = ("older", "mobility_aid")

# Engine defaults; config/profiles.yaml overrides each of them.
DEFAULTS = {
    "fixed_veh_green_s": 30.0,
    "fallback_health": 0.5,
    "recover_health": 0.7,
    "empty_hold_s": 2.0,
    "veh_max_green_s": 40.0,
    "veh_gap_s": 3.0,
    "veh_quiet_s": 10.0,
}


def ped_time_s(profile: dict, crossing_length_m: float) -> tuple[float, float]:
    """Standard WALK and CLEARANCE for a crossing: walk_min_s and length / design speed."""
    return float(profile["walk_min_s"]), crossing_length_m / float(profile["design_speed_mps"])


class RuleController:
    """Configurable controller.

    call:   "every_cycle" (fixed), "button" (actuated) or "camera".
    group_hold, extend: rules 2 and 3.
    early:  None, "walk" (Variant A) or "clearance" (Variant B: WALK and clearance).
    event_profile: rule 6, parameter swaps from profile["event_windows"].
    uses_camera: fallback (rule 7) applies, and the simulator gives this
    controller noisy camera observations instead of ground truth.
    """

    name = "rule"
    call = "camera"
    group_hold = False
    extend = False
    early: str | None = None
    event_profile = False
    uses_camera = True

    # ------------------------------------------------------------------ setup
    def reset(self, profile: dict, crossing_length_m: float) -> None:
        self.profile = {**DEFAULTS, **profile}
        self.L = float(crossing_length_m)
        p = self.profile
        self.walk_s, self.clear_s = ped_time_s(p, self.L)
        self.yellow_s, self.all_red_s, self.buffer_s = (float(p["yellow_s"]), float(p["all_red_s"]),
                                                        float(p["buffer_s"]))
        self.fixed_green_s = float(p["fixed_veh_green_s"])
        self.fixed_cycle_s = (self.fixed_green_s + self.yellow_s + self.all_red_s + self.walk_s
                              + self.clear_s + self.buffer_s)
        self.phase = Phase.VEH_GREEN
        self.elapsed = 0.0
        self.left = self.fixed_green_s if self.call == "every_cycle" else float(p["veh_min_green_s"])
        self.ext_used = 0.0
        self.cap_logged = False
        self.call_since: float | None = None
        self.fallback = False
        self.empty_for = 0.0
        self.queue_empty_for = 0.0
        self.skips = 0
        self.emergency = False
        self.started = False
        self._dt = 0.1

    # ---------------------------------------------------------------- helpers
    def _param(self, key: str, t: float) -> float:
        if self.event_profile and not self.fallback:
            for w in self.profile.get("event_windows", ()):
                if w["start_s"] <= t < w["end_s"] and key in w["overrides"]:
                    return float(w["overrides"][key])
        return float(self.profile[key])

    def _adaptive(self) -> bool:
        return self.call != "every_cycle" and not self.fallback

    def _enter(self, phase: Phase, duration: float, carry: float = 0.0) -> None:
        """Start a phase; a negative carry is time already overrun past the previous phase's end."""
        # Only a sub-tick overrun carries over; a phase held longer (emergency) never shortens the next one.
        over = -carry if -self._dt < carry < 0.0 else 0.0
        self.phase = phase
        self.elapsed = over
        self.left = duration - over

    def _green_left(self) -> float:
        if self.call == "every_cycle" or self.fallback:
            return self.fixed_green_s - self.elapsed
        return max(self._min_green - self.elapsed, 0.0)

    # ------------------------------------------------------------------- step
    def step(self, obs: Observation, dt: float) -> SignalCommand:
        reasons: list[str] = []
        t = obs.t
        self._dt = dt
        self._min_green = self._param("veh_min_green_s", t)
        self._update_fallback(obs, reasons)

        if not self.started:
            self.started = True
            if self.phase is Phase.VEH_GREEN:
                self.left = self._green_left()
            return self._cmd(reasons)

        self.elapsed += dt
        self.left = round(self.left - dt, 9)
        self._latch_call(obs)
        self._track_empty(obs, dt)
        self._track_queue(obs, dt)

        if obs.emergency and not self.emergency:
            reasons.append("preemption: emergency vehicle, holding vehicle green after any clearance")
        self.emergency = obs.emergency

        ph = self.phase
        if ph is Phase.VEH_GREEN:
            self._green(obs, reasons)
        elif ph is Phase.WALK:
            self._walk(obs, reasons)
        elif ph is Phase.CLEARANCE:
            self._clearance(obs, reasons)
        elif self.left <= EPS:
            if ph is Phase.VEH_YELLOW:
                self._enter(Phase.ALL_RED, self.all_red_s, self.left)
            elif ph is Phase.ALL_RED:
                if self.emergency:
                    self._enter(Phase.VEH_GREEN, 0.0)
                    self.left = self._green_left()
                    reasons.append("preemption: pedestrian phase held for the emergency vehicle")
                else:
                    self._start_walk(t)
            elif ph is Phase.BUFFER:
                self._enter(Phase.VEH_GREEN, 0.0)
                self.skips = 0
                self.left = self._green_left()
        return self._cmd(reasons)

    def _cmd(self, reasons: list[str]) -> SignalCommand:
        return SignalCommand(phase=self.phase, time_left_s=max(round(self.left, 6), 0.0),
                             extension_used_s=round(self.ext_used, 6), reason="; ".join(reasons))

    # ------------------------------------------------------------ rule 7
    def _update_fallback(self, obs: Observation, reasons: list[str]) -> None:
        if not self.uses_camera or self.call == "every_cycle":
            return
        h = obs.detection_health
        if not self.fallback and h < self.profile["fallback_health"]:
            self.fallback = True
            reasons.append(f"fallback: detection health {h:.2f}, running fixed timing")
        elif self.fallback and h >= self.profile["recover_health"]:
            self.fallback = False
            reasons.append(f"camera recovered: detection health {h:.2f}, adaptive control resumed")

    # ------------------------------------------------------------ rule 1
    def _latch_call(self, obs: Observation) -> None:
        if self.call == "every_cycle" or self.call_since is not None:
            return
        if self.phase in (Phase.WALK,):
            return
        if any(p.zone in WAITING for p in obs.peds):
            self.call_since = obs.t

    def _track_queue(self, obs: Observation, dt: float) -> None:
        self.queue_empty_for = self.queue_empty_for + dt if obs.veh_queue == 0 else 0.0

    def _track_empty(self, obs: Observation, dt: float) -> None:
        if any(p.zone != "done" for p in obs.peds):
            self.empty_for = 0.0
        else:
            self.empty_for += dt

    # ------------------------------------------------------------ VEH_GREEN
    def _green(self, obs: Observation, reasons: list[str]) -> None:
        if self.emergency:
            self.left = max(self._green_left(), 0.0)
            return
        if self.call == "every_cycle" or self.fallback:
            self.left = self.fixed_green_s - self.elapsed
            if self.left <= EPS:
                self._enter(Phase.VEH_YELLOW, self.yellow_s, self.left)
            return
        self.left = self._green_left()
        if self.call_since is None:
            # Rule 1: nobody waiting, so the pedestrian phase a fixed signal would run is skipped.
            if self.elapsed >= self.fixed_green_s + self.skips * self.fixed_cycle_s - EPS:
                self.skips += 1
                reasons.append("phase_skipped: no one waiting, vehicle green kept")
            return
        if self.elapsed < self._min_green - EPS:
            return
        serve, why = self._serve(obs)
        if serve:
            if why:
                reasons.append(why)
            self._enter(Phase.VEH_YELLOW, self.yellow_s)

    def _serve(self, obs: Observation) -> tuple[bool, str]:
        """Decide whether to end vehicle green for a waiting pedestrian (minimum green already served).

        Every non-fixed controller has vehicle detection: green ends once no
        vehicle has been queued for veh_gap_s (gap-out), and otherwise at
        veh_max_green_s. Nobody waits past ped_max_wait_s.

        Group hold (rule 2, adaptive_A/B) batches pedestrians while traffic is
        flowing: at a gap-out or at max green, it serves only once a group of
        group_size has gathered, a slow walker is waiting, or the longest wait
        reaches hold_max_s. When the road has been empty for veh_quiet_s, a
        lone walker is served at once. So it serves fewer, fuller pedestrian
        phases at busy times, and never ends green while vehicles are queued
        before max green.
        """
        t = obs.t
        waiting = [p for p in obs.peds if p.zone in WAITING]
        longest = max([p.wait_s for p in waiting] + [t - self.call_since])
        n = len(waiting)
        # Decide one tick early: waits start between ticks, so the tick that first crosses the limit can be
        # up to dt past it, and WALK would then show up to dt after ped_max_wait_s.
        if longest + self._dt >= self._param("ped_max_wait_s", t) - self.yellow_s - self.all_red_s - EPS:
            return True, f"group_served: longest wait {longest:.0f} s at the maximum" if self.group_hold else ""
        gap = self.queue_empty_for >= self._param("veh_gap_s", t) - EPS
        maxed = self.elapsed >= self._param("veh_max_green_s", t) - EPS
        if not self.group_hold:
            return gap or maxed, ""
        if self.queue_empty_for >= self._param("veh_quiet_s", t) - EPS:
            return True, f"group_served: road empty for {self._param('veh_quiet_s', t):g} s ({n} waiting)"
        if not (gap or maxed):
            return False, ""
        group = self._param("group_size", t)
        if n >= group:
            return True, f"group_served: {n} waiting (group size {group:g})"
        if any(p.kind in SLOW_KINDS for p in waiting):
            return True, f"group_served: slow walker waiting ({n} waiting)"
        if longest >= self._param("hold_max_s", t) - EPS:
            return True, f"group_served: longest wait {longest:.0f} s reached hold limit"
        return False, ""

    # ------------------------------------------------------------ WALK
    def _start_walk(self, t: float) -> None:
        self._enter(Phase.WALK, max(self._param("walk_min_s", t), self.walk_s))
        self.ext_used = 0.0
        self.cap_logged = False
        self.call_since = None

    def _walk(self, obs: Observation, reasons: list[str]) -> None:
        t = obs.t
        walk_min = self.walk_s
        if self.emergency and self.elapsed >= walk_min - EPS:
            self._enter(Phase.CLEARANCE, self.clear_s)
            self._extend(obs, reasons)
            return
        if self.emergency:
            self.left = min(self.left, walk_min - self.elapsed)
        else:
            self._extend(obs, reasons)
            if (self.early and self._adaptive() and self.elapsed >= walk_min - EPS
                    and self.left > EPS and self.empty_for >= self.profile["empty_hold_s"] - EPS):
                reasons.append(f"early_return: crossing empty, WALK ended {self.left:.1f} s early")
                self._enter(Phase.CLEARANCE, self.clear_s)
                return
        if self.left <= EPS:
            self._enter(Phase.CLEARANCE, self.clear_s, self.left)
            self._extend(obs, reasons)

    # ------------------------------------------------------------ CLEARANCE
    def _clearance(self, obs: Observation, reasons: list[str]) -> None:
        self._extend(obs, reasons)
        if (self.early == "clearance" and self._adaptive() and not self.emergency and self.left > EPS
                and self.empty_for >= self.profile["empty_hold_s"] - EPS):
            reasons.append(f"early_return: crossing empty, clearance ended {self.left:.1f} s early")
            self._enter(Phase.BUFFER, self.buffer_s)
            return
        if self.left <= EPS:
            self._enter(Phase.BUFFER, self.buffer_s, self.left)

    # ------------------------------------------------------------ rules 3, 4
    def _extend(self, obs: Observation, reasons: list[str]) -> None:
        if not (self.extend and self._adaptive()):
            return
        crossers = [p for p in obs.peds if p.zone == "crosswalk"]
        if not crossers:
            return
        p = self.profile
        floor = float(p["speed_floor_mps"])
        need, who = max(((self.L - c.pos_m) / max(c.speed_mps, floor), c.id) for c in crossers)
        ped_left = self.left + (self.clear_s if self.phase is Phase.WALK else 0.0)
        short = need + float(p["ext_margin_s"]) - ped_left
        if short <= EPS:
            return
        budget = self._param("ext_max_s", obs.t) - self.ext_used
        add = min(float(math.ceil(short - EPS)), budget)
        if add > EPS:
            self.left += add
            self.ext_used += add
            reasons.append(f"extension: ped {who} needs {need:.1f} s, {ped_left:.1f} s left, +{add:g} s")
        if short - add > EPS and not self.cap_logged:
            self.cap_logged = True
            reasons.append(f"cap_reached: extension cap {self._param('ext_max_s', obs.t):g} s reached, "
                           f"ped {who} still {short - add:.1f} s short")
