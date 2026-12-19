"""Task 2: safety invariants on 1,000 random scenarios (200 per controller), plus fallback = fixed.

Invariants (docs/plan.md, Safety invariants):
1. WALK is never shorter than walk_min_s; yellow, all-red and buffer are never changed.
2. Extension per cycle never exceeds ext_max_s.
3. No pedestrian waits longer than ped_max_wait_s; vehicles always get veh_min_green_s.
4. Vehicle green never starts while the observation shows a person in the crosswalk,
   unless the extension budget is spent (camera controllers, outside fallback).
5. With detection health at zero, output equals the fixed-time controller exactly.
"""

import random

import pytest
import yaml
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from crosswalk.controller import CONTROLLERS, get_controller, ped_time_s
from crosswalk.sim import CONFIG, load_scenarios
from crosswalk.sim.runner import run
from crosswalk.types import Observation, PedState, Phase

PROFILES = yaml.safe_load((CONFIG / "profiles.yaml").read_text())
DEFAULTS = load_scenarios()["defaults"]
KINDS = ["adult", "older", "mobility_aid", "child", "group", "distracted"]
EPS = 1e-6


@st.composite
def scenarios(draw):
    mix = {k: draw(st.floats(0.0, 1.0)) for k in KINDS}
    mix["adult"] += 0.05
    sc = {
        **DEFAULTS,
        "length_m": draw(st.floats(8.0, 30.0)),
        "duration_s": 240,
        "drain_s": 200,
        "peds": [{"rate_per_h": draw(st.integers(30, 1500)), "mix": mix}],
        "vehicles": {**DEFAULTS["vehicles"], "rate_per_h": draw(st.integers(0, 1100))},
        "sensing": {"miss_prob": draw(st.floats(0.0, 0.4)), "pos_sd_m": draw(st.floats(0.0, 0.5)),
                    "speed_sd_mps": draw(st.floats(0.0, 0.15))},
    }
    if draw(st.booleans()):
        a = draw(st.floats(0.0, 200.0))
        sc["sensing"]["outages"] = [{"start_s": a, "end_s": a + draw(st.floats(1.0, 60.0))}]
    emergency = draw(st.booleans())
    if emergency:
        a = draw(st.floats(0.0, 200.0))
        sc["emergencies"] = [{"start_s": a, "end_s": a + draw(st.floats(5.0, 40.0))}]
    profile = PROFILES[draw(st.sampled_from(sorted(PROFILES)))]
    return sc, profile, draw(st.integers(0, 10_000))


def check(trace, sc, profile, result, controller):
    walk_min, _ = ped_time_s(profile, sc["length_m"])
    fixed_lengths = {Phase.VEH_YELLOW: profile["yellow_s"], Phase.ALL_RED: profile["all_red_s"],
                     Phase.BUFFER: profile["buffer_s"]}
    dt = sc["dt"]
    runs = []           # [phase, ticks, start index]
    for i, (_, cmd, _) in enumerate(trace):
        if runs and runs[-1][0] is cmd.phase:
            runs[-1][1] += 1
        else:
            runs.append([cmd.phase, 1, i])
    emergency_t = [(e["start_s"], e["end_s"]) for e in sc.get("emergencies", [])]

    def near_emergency(i0, n):
        a, b = trace[i0][0].t, trace[i0 + n - 1][0].t
        return any(s - 60 <= b and a <= e + 60 for s, e in emergency_t)

    for k, (phase, n, i0) in enumerate(runs[:-1]):    # the last run is cut off by the end of the sim
        secs = n * dt
        if phase in fixed_lengths:
            # Exact, apart from a sub-tick overrun carried from a phase that was not a whole number of ticks.
            assert abs(secs - fixed_lengths[phase]) <= dt + EPS, (phase, secs)
        if phase is Phase.WALK:
            assert secs >= walk_min - EPS, ("WALK", secs)
        if phase is Phase.VEH_GREEN and k > 0:
            assert secs >= profile["veh_min_green_s"] - EPS, ("green", secs)

    for _, cmd, _ in trace:
        assert cmd.extension_used_s <= profile["ext_max_s"] + EPS

    if controller.uses_camera and controller.extend:
        cycle_cap, cycle_fallback = False, False
        for i, (obs, cmd, fb) in enumerate(trace):
            if cmd.phase is Phase.WALK and (i == 0 or trace[i - 1][1].phase is not Phase.WALK):
                cycle_cap, cycle_fallback = False, False
            cycle_cap |= cmd.extension_used_s >= profile["ext_max_s"] - EPS or "cap_reached" in cmd.reason
            cycle_fallback |= fb or obs.detection_health < profile["recover_health"]
            if cmd.phase is Phase.VEH_GREEN and i > 0 and trace[i - 1][1].phase is Phase.BUFFER:
                shown = [p for p in obs.peds if p.zone == "crosswalk"]
                if shown and not cycle_fallback:
                    assert cycle_cap, f"green at t={obs.t} with {len(shown)} shown in the crosswalk"

    if not emergency_t:
        assert result.metrics["ped_wait_max_s"] <= profile["ped_max_wait_s"] + EPS


@pytest.mark.parametrize("name", CONTROLLERS)
@settings(max_examples=200, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(case=scenarios())
def test_safety_invariants(name, case):
    sc, profile, seed = case
    c = get_controller(name)
    trace = []
    result = run(sc, c, profile, seed, trace=trace)
    check(trace, sc, profile, result, c)


@pytest.mark.parametrize("name", ["extend_only", "adaptive_A", "adaptive_B"])
@pytest.mark.parametrize("profile", sorted(PROFILES))
def test_zero_health_equals_fixed(name, profile):
    rng = random.Random(7)
    fixed, cam = get_controller("fixed"), get_controller(name)
    fixed.reset(PROFILES[profile], 17.0)
    cam.reset(PROFILES[profile], 17.0)
    for i in range(6000):
        peds = tuple(PedState(j, rng.choice(["waiting_near", "waiting_far", "crosswalk", "approach"]),
                              rng.uniform(0, 17), 0.0, rng.uniform(0.2, 1.6), rng.uniform(0, 60),
                              rng.choice(["adult", "older"]))
                     for j in range(rng.randint(0, 6)))
        obs = Observation(t=i * 0.1, peds=peds, veh_queue=rng.randint(0, 9), detection_health=0.0,
                          emergency=2000 <= i < 2300)
        a, b = fixed.step(obs, 0.1), cam.step(obs, 0.1)
        assert (a.phase, a.time_left_s, a.extension_used_s) == (b.phase, b.time_left_s, b.extension_used_s), i
