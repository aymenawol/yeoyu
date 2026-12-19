"""Run one scenario with one controller and one seed; return metrics, events and log ticks.

Metric definitions (results CSV columns, docs/contract.md):
- peds: people who finished crossing. stranded: people still in the crosswalk
  when vehicle green started. stranded_rate = stranded / peds.
- ped wait: kerb arrival until WALK is shown, or until stepping off if that
  is earlier (a late entrant); the person's own reaction time is not counted.
- veh delay: departure minus arrival per vehicle, zero for vehicles that never
  stopped; mean over all vehicles that arrived in the hour.
- returned_green_s: green handed back to vehicles compared with the fixed
  plan: time cut by early returns plus vehicle green held beyond the fixed
  plan's green because no one asked to cross. Zero for the fixed controller.
- cycles: pedestrian phases served. cycles_extended: those with any
  extension. cycles_cap_hit: those where someone still needed more time
  after the extension budget (ext_max_s) was spent.
  ext_mean_s: mean extension over extended cycles.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from crosswalk.controller.base import DEFAULTS
from crosswalk.sim.pedestrians import arrivals as make_arrivals
from crosswalk.sim.world import World
from crosswalk.types import Phase

EVENT_KINDS = ("extension", "cap_reached", "early_return", "phase_skipped", "group_served", "fallback",
               "preemption")


@dataclass
class RunResult:
    metrics: dict
    events: list = field(default_factory=list)
    ticks: list = field(default_factory=list)
    summary: dict = field(default_factory=dict)


def _events_from(cmd, t: float, prev_ext: float, returned: float) -> list[dict]:
    out = []
    for part in filter(None, (s.strip() for s in cmd.reason.split(";"))):
        kind, _, text = part.partition(":")
        if kind not in EVENT_KINDS:
            continue
        ev = {"t": round(t, 2), "kind": kind, "reason": text.strip()}
        if kind == "extension":
            ev["value_s"] = round(cmd.extension_used_s - prev_ext, 2)
        elif kind == "cap_reached":
            ev["value_s"] = round(cmd.extension_used_s, 2)
        elif kind == "early_return":
            ev["value_s"] = round(returned, 2)
        out.append(ev)
    return out


def run(scenario: dict, controller, profile: dict, seed: int,
        log_window: tuple[float, float] | None = None, trace: list | None = None) -> RunResult:
    """trace, if given, receives (observation, command, fallback flag) for every tick (tests use it)."""
    dt = float(scenario.get("dt", 0.1))
    duration = float(scenario["duration_s"])
    t_max = duration + float(scenario.get("drain_s", 600.0))
    L = float(scenario["length_m"])
    world = World(scenario, seed, make_arrivals(scenario["peds"], duration, np.random.default_rng([seed, 1])))
    camera = bool(getattr(controller, "uses_camera", False))
    controller.reset(profile, L)
    fixed_green = float(profile.get("fixed_veh_green_s", DEFAULTS["fixed_veh_green_s"]))
    is_fixed = getattr(controller, "call", "") == "every_cycle"

    events: list[dict] = []
    ticks: list[dict] = []
    cycles: list[list] = []           # [max extension used, cap reached] per pedestrian phase
    returned = 0.0
    green_start: float | None = None
    prev_phase: Phase | None = None
    prev_left = 0.0
    prev_ext = 0.0
    n = 0
    while True:
        t = round(n * dt, 6)
        if t >= duration and (world.all_done() or t >= t_max):
            break
        obs = world.observe(t, camera)
        cmd = controller.step(obs, dt)
        if trace is not None:
            trace.append((obs, cmd, bool(getattr(controller, "fallback", False))))
        phase = cmd.phase
        new = phase is not prev_phase

        early = 0.0
        if new and prev_phase in (Phase.WALK, Phase.CLEARANCE) and "early_return" in cmd.reason:
            early = max(prev_left - dt, 0.0)
            returned += early
        if new and phase is Phase.WALK:
            cycles.append([0.0, False])
        if cycles and phase in (Phase.WALK, Phase.CLEARANCE):
            cycles[-1][0] = max(cycles[-1][0], cmd.extension_used_s)
            if "cap_reached" in cmd.reason:
                cycles[-1][1] = True
        if new and phase is Phase.VEH_GREEN:
            green_start = t
        if new and prev_phase is Phase.VEH_GREEN and green_start is not None and not is_fixed:
            returned += max(0.0, (t - green_start) - fixed_green)

        if cmd.reason:
            events.extend(_events_from(cmd, t, prev_ext if cmd.extension_used_s >= prev_ext else 0.0, early))
        stranded = world.step(t, dt, phase, new, spawn=t < duration, time_left=cmd.time_left_s)
        for p in stranded:
            events.append({"t": round(t, 2), "kind": "stranded",
                           "reason": f"ped {p.id} ({p.a.kind}) still in the crosswalk at "
                                     f"{p.pos:.1f} of {L:g} m when vehicle green started"})
        if log_window and log_window[0] <= t < log_window[1]:
            ticks.append({"t": round(t, 1), "phase": phase.value, "time_left_s": round(cmd.time_left_s, 2),
                          "veh_queue": world.vehicles.queued, "peds": world.draw_peds(t),
                          "vehicles": world.vehicles.draw(t)})
        prev_phase, prev_left, prev_ext = phase, cmd.time_left_s, cmd.extension_used_s
        n += 1

    t_end = round(n * dt, 6)
    if phase is Phase.VEH_GREEN and green_start is not None and not is_fixed:
        returned += max(0.0, (t_end - green_start) - fixed_green)
    world.vehicles.finish(t_end)
    people = world.finished + [p for p in world.peds if p.zone == "done"]
    crossed = [p for p in people if p.step_t is not None]
    waits = np.array([min(p.step_t, p.served_t if p.served_t is not None else p.step_t) - p.kerb_t
                      for p in crossed] or [0.0])
    stranded_n = sum(1 for p in crossed if p.stranded)
    delays = np.array(world.vehicles.delays or [0.0])
    ext = [c[0] for c in cycles if c[0] > 1e-9]
    metrics = {
        "peds": len(crossed),
        "stranded": stranded_n,
        "stranded_rate": round(stranded_n / len(crossed), 4) if crossed else 0.0,
        "ped_wait_mean_s": round(float(waits.mean()), 2),
        "ped_wait_p95_s": round(float(np.percentile(waits, 95)), 2),
        "ped_wait_max_s": round(float(waits.max()), 2),
        "veh_delay_mean_s": round(float(delays.mean()), 2),
        "veh_queue_max": int(world.vehicles.queue_max),
        "returned_green_s": round(returned, 1),
        "cycles": len(cycles),
        "cycles_extended": len(ext),
        "cycles_cap_hit": sum(1 for c in cycles if c[1]),
        "ext_mean_s": round(float(np.mean(ext)), 2) if ext else 0.0,
    }
    summary = {k: metrics[k] for k in ("peds", "stranded", "ped_wait_mean_s", "veh_delay_mean_s",
                                       "returned_green_s")}
    return RunResult(metrics=metrics, events=events, ticks=ticks, summary=summary)
