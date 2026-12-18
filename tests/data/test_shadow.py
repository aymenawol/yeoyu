"""Shadow mode on a small synthetic stream (test input only), plus the real
SinD sample when it has been loaded."""

import json
from pathlib import Path

import jsonschema
import pytest

from crosswalk import shadow
from crosswalk.types import Phase, SignalCommand

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "schemas" / "event_log.schema.json").read_text())
KR = shadow.load_profile("KR")


def synthetic_stream(n=600, dt=0.1):
    """60 s: recorded WALK 10-20 s, CLEARANCE 20-30 s; ped 7 on the crosswalk 15-35 s."""
    ticks = []
    for k in range(n):
        t = round(k * dt, 3)
        rec = "WALK" if 10 <= t < 20 else "CLEARANCE" if 20 <= t < 30 else "VEH_GREEN"
        peds = []
        if 5 <= t < 15:
            peds.append({"id": 7, "zone": "waiting_near", "pos_m": 0.0, "lat_m": 0.0, "speed_mps": 0.0,
                         "wait_s": round(t - 5, 1), "kind": "unknown"})
        elif 15 <= t < 35:
            peds.append({"id": 7, "zone": "crosswalk", "pos_m": round(0.5 * (t - 15), 2), "lat_m": 0.0,
                         "speed_mps": 0.5, "wait_s": 0.0, "kind": "unknown"})
        veh = [{"id": 1, "lane": 0, "pos_m": -10.0, "speed_mps": 0.0 if rec != "VEH_GREEN" else 8.0}]
        ticks.append({"t": t, "recorded_phase": rec, "recorded_time_left_s": 1.0, "veh_queue": 1,
                      "peds": peds, "vehicles": veh})
    return {"meta": {"crosswalk": "T", "crossing_length_m": 10.0, "dt": dt, "detection_health": 1.0},
            "ticks": ticks}


class Scripted:
    """Walk 10-18 s with a 2 s extension at 12 s, ended early at 16 s; clearance to 24 s."""
    name = "scripted"

    def reset(self, profile, length):
        self.t = -0.1

    def step(self, obs, dt):
        self.t = obs.t
        t = self.t
        ext = 2.0 if 12 <= t < 24 else 0.0
        if 10 <= t < 16:
            return SignalCommand(Phase.WALK, 18 - t, ext, "ped 7 slow" if abs(t - 12) < 1e-6 else "")
        if 16 <= t < 24:
            return SignalCommand(Phase.CLEARANCE, 24 - t, ext, "")
        return SignalCommand(Phase.VEH_GREEN, 1.0, 0.0, "")


def test_run_counts_events():
    res = shadow.run(synthetic_stream(), Scripted(), KR, "KR")
    kinds = [e["kind"] for e in res["events"]]
    assert kinds == ["extension", "early_return", "stranded"]
    s = res["summary"]
    assert s["extensions"] == 1 and s["extension_s"] == pytest.approx(2.0)
    assert s["early_returns"] == 1 and s["returned_s"] == pytest.approx(2.0, abs=0.11)
    # recorded clearance ends at 30 s with ped 7 at 7.5 m; shadow clearance ends at 24 s with ped 7 at 4.5 m
    assert s["recorded_stranded"] == 1 and s["shadow_stranded"] == 1 and s["stranded_covered"] == 0
    assert s["recorded_ped_phases"] == 1 and s["shadow_ped_phases"] == 1


def test_event_log_validates_and_uses_recorded_waits():
    stream = synthetic_stream()
    res = shadow.run(stream, Scripted(), KR, "KR")
    log = shadow.event_log(stream, res, "synthetic", 0.0, 60.0)
    jsonschema.validate(log, SCHEMA)
    assert log["meta"]["source"] == "shadow"
    assert log["summary"]["peds"] == 1 and log["summary"]["stranded"] == 1
    assert log["summary"]["ped_wait_mean_s"] == pytest.approx(9.9)
    assert log["summary"]["veh_delay_mean_s"] == pytest.approx(20.0, abs=0.11)  # stopped 10-30 s


def test_stub_controller_through_get_controller():
    ctrl = shadow.get_controller("stub")
    res = shadow.run(synthetic_stream(), ctrl, KR, "KR")
    log = shadow.event_log(synthetic_stream(), res, "synthetic", 0.0, 60.0)
    jsonschema.validate(log, SCHEMA)
    assert log["meta"]["controller"] == "stub_fixed"


def test_busiest_window():
    assert shadow.busiest_window(synthetic_stream(), 20.0) == pytest.approx(10.0, abs=5.0)


def test_summary_rows_replace_same_key(tmp_path):
    row = {c: 0 for c in shadow.SUMMARY_COLUMNS} | {"recording": "r", "crosswalk": "W",
                                                   "controller": "c", "profile": "KR"}
    p = tmp_path / "s.csv"
    shadow.write_summary([row], p)
    shadow.write_summary([row | {"extensions": 5}], p)
    lines = p.read_text().strip().splitlines()
    assert len(lines) == 2 and lines[1].split(",")[shadow.SUMMARY_COLUMNS.index("extensions")] == "5"


STREAM = ROOT / "data" / "tracks" / "sind_8_2_1_W.json"


@pytest.mark.skipif(not STREAM.exists(), reason="run python -m crosswalk.data.sind load first")
def test_sample_recording(tmp_path):
    written = shadow.shadow("8_2_1", "stub", "KR", ["W"], results=tmp_path)
    log = json.loads(written[0].read_text())
    jsonschema.validate(log, SCHEMA)
    assert log["meta"]["scenario"] == "sind_8_2_1_W"
    assert 1700 <= len(log["ticks"]) <= 1800
