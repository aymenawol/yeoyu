"""Task 3: simulator basics; Task 4: writers."""

import csv
import json

import jsonschema
import pytest

from crosswalk.controller import get_controller
from crosswalk.sim import ROOT, load_scenarios, profile_for, scenario
from crosswalk.sim.pedestrians import Arrival, arrivals
from crosswalk.sim.runner import run
from crosswalk.sim.vehicles import Approach
from crosswalk.sim.world import World
from crosswalk.sim.writers import RESULT_COLUMNS, event_log, pick_window, write_log, write_results
from crosswalk.types import Phase

import numpy as np

SCHEMA = json.loads((ROOT / "schemas" / "event_log.schema.json").read_text())


def lone_world(speed=1.0, length=20.0):
    sc = {**load_scenarios()["defaults"], "length_m": length, "sensing": {}}
    a = Arrival(t=0.0, side=0, kind="adult", speed=speed, react=0.0, late_u=1.0, lat=0.0)
    return World(sc, 0, [a])


def test_lone_walker_crosses_20m_in_20s():
    w = lone_world(1.0)
    t, dt = 0.0, 0.1
    for i in range(400):                      # 40 s of WALK: approach (8 m), then the crossing
        w.step(round(i * dt, 6), dt, Phase.WALK, i == 0)
    p = (w.finished + w.peds)[0]
    assert p.step_t is not None and p.done_t is not None
    assert abs((p.done_t - p.step_t) - 20.0) <= dt + 1e-9


def test_waiting_until_walk_then_reaction():
    sc = {**load_scenarios()["defaults"], "length_m": 10.0, "sensing": {}}
    w = World(sc, 0, [Arrival(0.0, 1, "older", 1.0, 1.5, 1.0, 0.0)])
    for i in range(200):
        w.step(round(i * 0.1, 6), 0.1, Phase.VEH_GREEN, i == 0)
    p = w.peds[0]
    assert p.zone == "waiting" and p.step_t is None
    for i in range(200, 230):
        w.step(round(i * 0.1, 6), 0.1, Phase.WALK, i == 200)
    assert p.zone == "crosswalk" and abs(p.step_t - (20.0 + 1.5)) < 0.15


def test_same_seed_same_run_and_different_seed_differs():
    sc = scenario("senior_zone_30m")
    sc["duration_s"] = 600
    prof = profile_for("KR", sc)
    a = run(sc, get_controller("adaptive_A"), prof, 5, log_window=(0, 120))
    b = run(sc, get_controller("adaptive_A"), prof, 5, log_window=(0, 120))
    c = run(sc, get_controller("adaptive_A"), prof, 6)
    assert a.metrics == b.metrics and a.events == b.events and a.ticks == b.ticks
    assert a.metrics != c.metrics


def test_controllers_see_the_same_people():
    sc = scenario("commute_peak")
    sc["duration_s"] = 600
    peds = {run(sc, get_controller(n), profile_for("KR", sc), 3).metrics["peds"] for n in ("fixed", "adaptive_A")}
    assert len(peds) == 1


def test_arrival_rate_close_to_configured():
    rng = np.random.default_rng(1)
    got = len(arrivals([{"rate_per_h": 600, "mix": {"group": 0.5, "adult": 0.5}}], 36_000, rng)) / 10
    assert 540 <= got <= 660


def test_vehicle_queue_discharges_at_saturation_headway():
    ap = Approach({"rate_per_h": 0, "lanes": 1, "headway_s": 2.0, "startup_s": 2.0}, 100, np.random.default_rng(0))
    ap.arrivals = [(0.0, 0)] * 5
    for i in range(100):
        ap.step(i * 0.1, 0.1, green=False)
    assert ap.queued == 5
    for i in range(100, 250):
        ap.step(i * 0.1, 0.1, green=True)
    assert ap.queued == 0
    assert [round(d, 1) for d in ap.delays] == [12.0, 14.0, 16.0, 18.0, 20.0]


def test_bad_sensing_outage_triggers_fallback_event():
    sc = scenario("bad_sensing")
    r = run(sc, get_controller("adaptive_A"), profile_for("KR", sc), 1)
    fb = [e for e in r.events if e["kind"] == "fallback"]
    assert fb and all(1800 <= e["t"] < 2100 for e in fb)


def test_emergency_preemption_logged():
    sc = scenario("emergency_vehicle")
    r = run(sc, get_controller("adaptive_A"), profile_for("KR", sc), 1)
    assert any(e["kind"] == "preemption" for e in r.events)


def test_event_log_validates_and_has_window(tmp_path):
    sc = scenario("senior_zone_30m")
    sc["duration_s"] = 600
    full = run(sc, get_controller("adaptive_B"), profile_for("KR", sc), 2)
    window = pick_window(full.events, 600)
    r = run(sc, get_controller("adaptive_B"), profile_for("KR", sc), 2, log_window=window)
    meta = {"scenario": "senior_zone_30m", "controller": "adaptive_B", "profile": "KR", "seed": 2,
            "crossing_length_m": 30.0, "dt": 0.1}
    log = event_log(meta, r.ticks, r.events, window, r.summary)
    jsonschema.validate(log, SCHEMA)
    assert len(log["ticks"]) == 1800
    assert all(window[0] <= e["t"] < window[1] for e in log["events"])
    write_log(log, tmp_path / "x.json")
    jsonschema.validate(json.loads((tmp_path / "x.json").read_text()), SCHEMA)


def test_results_csv_columns_match_contract(tmp_path):
    sc = scenario("quiet_night")
    sc["duration_s"] = 300
    r = run(sc, get_controller("fixed"), profile_for("KR", sc), 1)
    row = {"scenario": "quiet_night", "controller": "fixed", "profile": "KR", "seed": 1, **r.metrics}
    write_results([row], tmp_path / "r.csv")
    header = next(csv.reader((tmp_path / "r.csv").open()))
    contract = next(csv.reader((ROOT / "fixtures" / "sample_results.csv").open()))
    assert header == RESULT_COLUMNS == contract


def test_pick_window_prefers_events():
    evs = [{"t": 500.0 + i, "kind": "stranded"} for i in range(3)]
    a, b = pick_window(evs, 3600)
    assert a <= 500 and b > 502
