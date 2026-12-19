import importlib.util
from pathlib import Path

import pytest
import yaml

from crosswalk.types import Observation, Phase

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("stub_controller", ROOT / "tests" / "stubs" / "stub_controller.py")
stub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stub)
KR = yaml.safe_load((ROOT / "config" / "profiles.yaml").read_text())["KR"]
EMPTY = Observation(t=0.0, peds=(), veh_queue=0, detection_health=1.0, emergency=False)


def phase_seconds(ctrl, seconds, dt=0.1):
    out = {}
    for _ in range(round(seconds / dt)):
        cmd = ctrl.step(EMPTY, dt)
        out[cmd.phase] = out.get(cmd.phase, 0) + dt
        assert cmd.time_left_s >= 0 and cmd.extension_used_s == 0
    return out


def test_cycle_order_and_lengths():
    c = stub.get_controller("stub")
    c.reset(KR, 20.0)
    cycle = KR["veh_min_green_s"] + 3 + 1 + KR["walk_min_s"] + 20.0 / KR["design_speed_mps"] + 1
    secs = phase_seconds(c, cycle * 3)
    assert secs[Phase.WALK] == pytest.approx(3 * KR["walk_min_s"], abs=0.25)
    assert secs[Phase.CLEARANCE] == pytest.approx(3 * 20.0, abs=0.25)
    assert set(secs) == set(Phase)


def test_reason_only_on_change():
    c = stub.get_controller("stub_fixed")
    c.reset(KR, 10.0)
    reasons = [c.step(EMPTY, 0.1).reason for _ in range(int((KR["veh_min_green_s"] + 10) * 10))]
    assert reasons[0] == ""
    assert sum(bool(r) for r in reasons) >= 3


def test_unknown_name():
    with pytest.raises(KeyError):
        stub.get_controller("adaptive_A")
