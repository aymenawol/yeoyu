"""Loader tests on small synthetic tracks (test inputs only, never results),
plus checks on the real SinD sample when it has been downloaded."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from crosswalk.data import sind
from crosswalk.data.crossings import Crosswalk, extract_crossings, ped_states

ROOT = Path(__file__).resolve().parents[2]
CW = Crosswalk(name="T", a=(0.0, 0.0), b=(0.0, 10.0), width_m=4.0, walk_light=1, veh_light=2)


def walk(points, dt=0.1):
    """Piecewise-linear synthetic track through (t, x, y) waypoints."""
    t = np.arange(points[0][0], points[-1][0] + dt / 2, dt)
    tp, xp, yp = zip(*points)
    x, y = np.interp(t, tp, xp), np.interp(t, tp, yp)
    v = np.hypot(np.gradient(x, dt), np.gradient(y, dt))
    return pd.DataFrame({"t": np.round(t, 3), "x": x, "y": y, "speed_mps": v})


def test_projection():
    s, lat = CW.project([0.0, 1.0, 0.0], [5.0, 5.0, -2.0])
    assert s.tolist() == pytest.approx([5.0, 5.0, -2.0])
    assert np.abs(lat).tolist() == pytest.approx([0.0, 1.0, 0.0])
    assert CW.length_m == pytest.approx(10.0)


def test_straight_crossing_speed():
    tr = walk([(0, 0.5, -3), (3, 0.5, 0), (13, 0.5, 10), (16, 0.5, 13)])  # 1.0 m/s
    (c,) = extract_crossings(tr, CW)
    assert c["direction"] == "a_to_b"
    assert c["speed_mps"] == pytest.approx(1.0, abs=0.02)
    assert c["distance_m"] == pytest.approx(10.0, abs=0.15)


def test_reverse_crossing():
    tr = walk([(0, 0, 12), (2, 0, 10), (22, 0, 0), (24, 0, -2)])  # 0.5 m/s
    (c,) = extract_crossings(tr, CW)
    assert c["direction"] == "b_to_a"
    assert c["speed_mps"] == pytest.approx(0.5, abs=0.02)


def test_turning_back_is_not_a_crossing():
    tr = walk([(0, 0, -2), (2, 0, 0), (7, 0, 5), (12, 0, 0), (14, 0, -2)])
    assert extract_crossings(tr, CW) == []


def test_walking_alongside_is_not_a_crossing():
    tr = walk([(0, 6, -2), (12, 6, 12)])  # 6 m off the centre line
    assert extract_crossings(tr, CW) == []


def test_ped_states_zones_and_pos():
    tr = walk([(0, 0, 13), (5, 0, 13), (6, 0, 12), (8, 0, 10), (18, 0, 0), (20, 0, -2)])
    st = ped_states(tr, CW)
    zones = st["zone"].tolist()
    assert zones[0] == "waiting_far"
    assert "crosswalk" in zones and zones[-1] == "done"
    cw = st[st.zone == "crosswalk"]
    assert cw["pos_m"].is_monotonic_increasing          # pos_m counts from the start end
    assert cw["pos_m"].iloc[0] < 0.5 and cw["pos_m"].iloc[-1] > 9.5
    waiting = st[st.zone == "waiting_far"]
    # in the far waiting zone (s 10..14) from t=0 until stepping off the curb at t=8
    assert waiting["wait_s"].max() == pytest.approx(7.9, abs=0.15)


def lights_table():
    # light 1 (walk): green 0-10, yellow 10-13, red after; light 2 (vehicles): red to 14, green 14-40
    return pd.DataFrame({"t_s": [-5.0, 10.0, 13.0, 14.0, 40.0],
                         1: [1, 3, 0, 0, 0], 2: [0, 0, 0, 1, 3]})


def test_phase_mapping():
    lt = sind.LightTimeline(lights_table())
    assert lt.phase(5.0, 1, 2) == ("WALK", pytest.approx(5.0))
    assert lt.phase(11.0, 1, 2)[0] == "CLEARANCE"
    assert lt.phase(13.5, 1, 2)[0] == "BUFFER"
    assert lt.phase(20.0, 1, 2) == ("VEH_GREEN", pytest.approx(20.0))
    assert lt.phase(41.0, 1, 2)[0] == "VEH_YELLOW"


def test_stranded_and_late_flags():
    lt = sind.LightTimeline(lights_table())
    slow = walk([(0, 0, -1), (1, 0, 0), (21, 0, 10), (22, 0, 11)]).assign(id=1)   # in crosswalk at t=13
    # enters on yellow at 10.5, off the road at 12.8, before red at 13
    late = walk([(10, 0, -1), (10.5, 0, 0), (12.8, 0, 10), (13.3, 0, 11)]).assign(id=2)
    peds = pd.concat([slow, late]).assign(speed_raw=lambda d: d.speed_mps)
    cx = sind.crossings_table(peds, [CW], lt).set_index("ped_id")
    assert bool(cx.loc[1, "stranded"]) and not bool(cx.loc[1, "late_entry"])
    assert bool(cx.loc[2, "late_entry"]) and not bool(cx.loc[2, "stranded"])


def test_static_tracks_dropped():
    df = pd.DataFrame({"id": [1, 1, 1, 2, 2], "x": [0, 0.1, 0.2, 0, 3], "y": [0, 0, 0.1, 0, 0]})
    assert sind.static_track_ids(df, 1.0) == [1]


def test_crosswalk_from_osm(tmp_path):
    deg_x, deg_y = 1 / sind.M_PER_DEG_LON, 1 / sind.M_PER_DEG_LAT
    pts = {"1": (0, 0), "2": (10, 0), "3": (-2, 4), "4": (12, 4)}  # right bound overshoots
    nodes = "".join(f'<node id="{k}" lat="{y * deg_y}" lon="{x * deg_x}"/>' for k, (x, y) in pts.items())
    osm = (f'<osm>{nodes}<way id="10"><nd ref="1"/><nd ref="2"/></way><way id="11"><nd ref="3"/><nd ref="4"/></way>'
           '<relation id="5"><member type="way" role="left" ref="10"/><member type="way" role="right" ref="11"/>'
           '<tag k="type" v="lanelet"/><tag k="subtype" v="crosswalk"/><tag k="name" v="X_crosswalk"/></relation></osm>')
    p = tmp_path / "m.osm"
    p.write_text(osm)
    (c,) = sind.crosswalks_from_osm(p)
    assert c["name"] == "X"
    assert c["length_m"] == pytest.approx(10.0, abs=0.01)
    assert c["width_m"] == pytest.approx(4.0, abs=0.01)
    assert c["a"] == pytest.approx([0.0, 2.0], abs=0.01)


SAMPLE = ROOT / "data" / "raw" / "sind" / "Tianjin" / "8_2_1"


@pytest.mark.skipif(not (SAMPLE / "Ped_smoothed_tracks.csv").exists(), reason="SinD sample not downloaded")
def test_sample_recording(tmp_path):
    res = sind.load("8_2_1", tracks=tmp_path / "tracks", results=tmp_path / "results")
    cx = res["crossings"]
    assert len(cx) > 10
    raw = pd.read_csv(SAMPLE / "Ped_smoothed_tracks.csv")
    _, cws = sind.load_site()
    axis = {c.name: c.axis for c in cws}
    for r in cx.head(10).itertuples():   # speed = distance along the axis / time, from raw rows
        tr = raw[raw.track_id == f"P{r.ped_id}"].set_index("timestamp_ms")
        a = tr.loc[tr.index[np.isclose(tr.index / 1000, r.t_enter_s, atol=1e-3)][0]]
        b = tr.loc[tr.index[np.isclose(tr.index / 1000, r.t_exit_s, atol=1e-3)][0]]
        d = abs((b.x - a.x) * axis[r.crosswalk][0] + (b.y - a.y) * axis[r.crosswalk][1])
        assert r.speed_mps == pytest.approx(d / (r.t_exit_s - r.t_enter_s), rel=1e-3)
    stream = (tmp_path / "tracks" / "sind_8_2_1_W.json")
    assert stream.exists()
    assert (tmp_path / "results" / "observations_sind.csv").exists()
