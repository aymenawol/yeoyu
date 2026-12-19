"""Task 1: fixed and actuated phase order and durations per profile."""

import pytest
import yaml

from crosswalk.controller import CONTROLLERS, get_controller, ped_time_s
from crosswalk.sim import CONFIG
from crosswalk.types import Observation, PedState, Phase

PROFILES = yaml.safe_load((CONFIG / "profiles.yaml").read_text())
ORDER = [Phase.VEH_GREEN, Phase.VEH_YELLOW, Phase.ALL_RED, Phase.WALK, Phase.CLEARANCE, Phase.BUFFER]
DT = 0.1


def runs(ctrl, obs_fn, seconds):
    """Phases as [(phase, seconds)] run-length encoded."""
    out = []
    for i in range(int(round(seconds / DT))):
        cmd = ctrl.step(obs_fn(i * DT), DT)
        if out and out[-1][0] is cmd.phase:
            out[-1][1] += 1
        else:
            out.append([cmd.phase, 1])
    return [(p, round(n * DT, 1)) for p, n in out]


def empty(t):
    return Observation(t=t, peds=(), veh_queue=3, detection_health=1.0, emergency=False)


def waiting(t, queue=0):
    return Observation(t=t, peds=(PedState(1, "waiting_near", 0.0, 0.0, 0.0, 5.0, "adult"),), veh_queue=queue,
                       detection_health=1.0, emergency=False)


@pytest.mark.parametrize("profile,expected", [("US", 25.7), ("KR", 27.0), ("KR_PROTECTED", 35.6)])
def test_pedestrian_time_for_20m(profile, expected):
    walk, clear = ped_time_s(PROFILES[profile], 20.0)
    assert round(walk + clear, 1) == expected


@pytest.mark.parametrize("profile", ["US", "KR", "KR_PROTECTED"])
def test_fixed_phase_order_and_durations(profile):
    p = PROFILES[profile]
    c = get_controller("fixed")
    c.reset(p, 20.0)
    walk, clear = ped_time_s(p, 20.0)
    cycle = p["fixed_veh_green_s"] + p["yellow_s"] + p["all_red_s"] + walk + clear + p["buffer_s"]
    seq = runs(c, empty, 2 * cycle + 1)
    phases = [s[0] for s in seq]
    assert phases[:7] == ORDER + [Phase.VEH_GREEN]
    d = dict(seq[:6])
    assert d[Phase.VEH_GREEN] == p["fixed_veh_green_s"]
    assert d[Phase.VEH_YELLOW] == p["yellow_s"]
    assert d[Phase.ALL_RED] == p["all_red_s"]
    assert d[Phase.WALK] == walk
    assert abs(d[Phase.CLEARANCE] - clear) <= DT
    assert d[Phase.BUFFER] == p["buffer_s"]
    assert abs(d[Phase.WALK] + d[Phase.CLEARANCE] - (walk + clear)) <= DT


def test_actuated_rests_in_green_without_a_call():
    c = get_controller("actuated")
    c.reset(PROFILES["KR"], 20.0)
    assert {s[0] for s in runs(c, empty, 300)} == {Phase.VEH_GREEN}


@pytest.mark.parametrize("profile", ["US", "KR", "KR_PROTECTED"])
def test_actuated_serves_call_after_min_green_with_standard_length(profile):
    p = PROFILES[profile]
    c = get_controller("actuated")
    c.reset(p, 20.0)
    seq = runs(c, waiting, 120)
    assert [s[0] for s in seq[:6]] == ORDER
    d = dict(seq[:6])
    walk, clear = ped_time_s(p, 20.0)
    assert d[Phase.VEH_GREEN] == p["veh_min_green_s"]
    assert d[Phase.WALK] == walk and abs(d[Phase.CLEARANCE] - clear) <= DT


@pytest.mark.parametrize("name", ["actuated", "extend_only"])
def test_green_holds_for_queued_vehicles_until_max_green(name):
    p = PROFILES["KR"]
    c = get_controller(name)
    c.reset(p, 20.0)
    seq = runs(c, lambda t: waiting(t, queue=5), 120)
    assert seq[0] == (Phase.VEH_GREEN, p["veh_max_green_s"])


def test_time_left_counts_down_without_jumps():
    c = get_controller("fixed")
    c.reset(PROFILES["KR"], 20.0)
    prev = None
    for i in range(1500):
        cmd = c.step(empty(i * DT), DT)
        if prev and prev.phase is cmd.phase:
            assert abs(prev.time_left_s - cmd.time_left_s - DT) < 1e-6
        prev = cmd


def test_get_controller_names():
    assert CONTROLLERS == ["fixed", "actuated", "extend_only", "adaptive_A", "adaptive_B"]
    for name in CONTROLLERS:
        assert get_controller(name).name == name
    with pytest.raises(KeyError):
        get_controller("nope")
