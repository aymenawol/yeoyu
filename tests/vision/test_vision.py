"""Vision pipeline pieces: homography, camera registration, speeds, verdicts, site file."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from crosswalk.vision.calibrate import apply, crosswalk_homography, homography
from crosswalk.vision.events import ped_phase_left, verdict
from crosswalk.vision.speed import ground_tracks
from crosswalk.vision.stabilize import to_reference

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "config" / "sites" / "pexels_30935166.yaml"


def shift(dx: float, dy: float) -> np.ndarray:
    return np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1]], float)


# --- homography ---------------------------------------------------------------

def test_corners_map_to_the_ground_rectangle():
    corners = np.array([[536, 334], [509, 1132], [2099, 1133], [2080, 342]], float)
    h, h_inv = crosswalk_homography(corners, 17.0, 33.4)
    ground = apply(h, corners)
    np.testing.assert_allclose(ground, [[0, 0], [17, 0], [17, 33.4], [0, 33.4]], atol=1e-6)
    np.testing.assert_allclose(apply(h_inv, ground), corners, atol=1e-6)


def test_homography_recovers_a_known_perspective_map():
    h_true = np.array([[0.9, 0.1, 5], [-0.05, 1.1, -3], [1e-4, 2e-4, 1]])
    src = np.array([[0, 0], [100, 0], [100, 80], [0, 80]], float)
    h = homography(src, apply(h_true, src))
    pts = np.array([[10, 20], [55, 70], [90, 5]], float)
    np.testing.assert_allclose(apply(h, pts), apply(h_true, pts), atol=1e-6)


def test_homography_needs_four_points():
    with pytest.raises(ValueError):
        homography(np.zeros((3, 2)), np.zeros((3, 2)))


# --- camera registration ------------------------------------------------------

def test_to_reference_chains_pairwise_shifts():
    # camera pans so content moves 10 px left each frame: frame k -> k-1 adds 10 px
    pairwise = [np.eye(3)] + [shift(10, 0)] * 4
    m = to_reference(pairwise, ref=2)
    np.testing.assert_allclose(apply(m[2], [[0, 0]]), [[0, 0]])
    np.testing.assert_allclose(apply(m[0], [[0, 0]]), [[-20, 0]])
    np.testing.assert_allclose(apply(m[4], [[0, 0]]), [[20, 0]])


def test_fill_chained_bridges_unmatched_frames():
    from crosswalk.vision.stabilize import fill_chained

    # true frame k -> ref (frame 1) is a shift of 10*(k-1); frames 0, 3 and 4 had no direct match
    pair = [np.eye(3)] + [shift(10, 0)] * 4
    direct = [None, np.eye(3), shift(10, 0), None, None]
    out = fill_chained(direct, pair)
    for k in range(5):
        np.testing.assert_allclose(out[k], shift(10 * (k - 1), 0))
    with pytest.raises(ValueError):
        fill_chained([None, None], [np.eye(3)] * 2)


def test_pair_transform_finds_a_pure_shift():
    cv2 = pytest.importorskip("cv2")
    from crosswalk.vision.stabilize import pair_transform

    rng = np.random.default_rng(0)
    base = cv2.GaussianBlur((rng.random((400, 600)) * 255).astype(np.uint8), (5, 5), 0)
    prev = base[50:350, 50:550]
    cur = base[50:350, 62:562]          # camera moved 12 px right: content moves 12 px left
    m, inliers = pair_transform(prev, cur)
    assert inliers > 50
    np.testing.assert_allclose(apply(m, [[100, 100]]), [[112, 100]], atol=0.5)


# --- speeds -------------------------------------------------------------------

def boxes_walking(v_px_per_frame: float, frames: int, track_id: int = 1, cls: str = "person") -> pd.DataFrame:
    f = np.arange(frames)
    x = 100 + v_px_per_frame * f
    return pd.DataFrame({"frame": f, "track_id": track_id, "cls": cls, "conf": 0.9,
                         "x1": x - 5, "y1": 40.0, "x2": x + 5, "y2": 60.0})


def test_constant_walk_gives_its_speed():
    fps, px_per_m = 24.0, 50.0
    h = np.diag([1 / px_per_m, 1 / px_per_m, 1.0])
    tr = ground_tracks(boxes_walking(1.2 * px_per_m / fps, 96), h, fps)
    np.testing.assert_allclose(tr["speed_mps"], 1.2, atol=1e-6)
    np.testing.assert_allclose(tr["gy"], 60 / px_per_m)     # feet are the box bottom


def test_short_tracks_are_dropped():
    h = np.eye(3)
    assert ground_tracks(boxes_walking(1.0, 40), h, 24.0, min_track_s=2.0).empty


def test_per_frame_homographies_remove_camera_motion():
    # a person standing still while the camera pans: pixels move, ground does not
    fps, frames = 24.0, 72
    boxes = boxes_walking(-4.0, frames)                       # content drifts 4 px/frame left
    motion = np.stack([shift(4.0 * k, 0) for k in range(frames)])   # frame k -> frame 0
    h = np.stack([np.diag([0.02, 0.02, 1.0]) @ m for m in motion])
    tr = ground_tracks(boxes, h, fps)
    np.testing.assert_allclose(tr["speed_mps"], 0.0, atol=1e-9)


def test_median_removes_a_one_frame_jump():
    fps = 24.0
    b = boxes_walking(0.0, 72)
    b.loc[30, ["x1", "x2"]] += 200          # detector glitch on one frame
    tr = ground_tracks(b, np.diag([0.02, 0.02, 1.0]), fps)
    assert tr["speed_mps"].max() < 1e-9


# --- verdicts -----------------------------------------------------------------

TIMELINE = [{"start_s": 0, "phase": "WALK"}, {"start_s": 7, "phase": "CLEARANCE"},
            {"start_s": 20, "phase": "VEH_GREEN"}]


def test_phase_left():
    assert ped_phase_left(0.0, TIMELINE) == 20.0
    assert ped_phase_left(12.5, TIMELINE) == 7.5
    assert ped_phase_left(25.0, TIMELINE) is None
    assert ped_phase_left(-1.0, TIMELINE) is None
    looping = TIMELINE + [{"start_s": 60, "phase": "LOOP"}]
    assert ped_phase_left(62.0, looping) == 18.0


def test_verdict_heading_far_curb():
    v = verdict(gy=4.0, vy=1.0, speed=1.0, length_m=14.0, left_s=12.0)
    assert (v.remaining_m, v.needed_s, v.makes_it) == (10.0, 10.0, True)
    assert verdict(4.0, 1.0, 0.7, 14.0, 12.0).makes_it is False


def test_verdict_heading_back_and_floor():
    v = verdict(gy=4.0, vy=-0.5, speed=0.5, length_m=14.0, left_s=5.0)
    assert v.remaining_m == 4.0 and v.needed_s == 8.0 and v.makes_it is False
    still = verdict(gy=7.0, vy=0.0, speed=0.0, length_m=14.0, left_s=30.0)
    assert still.needed_s == pytest.approx(7.0 / 0.3)        # speed floor
    assert verdict(7.0, 1.0, 1.0, 14.0, None).makes_it is None


# --- site file and demo wiring ------------------------------------------------

def test_site_file_is_complete_and_honest():
    site = yaml.safe_load(SITE.read_text())
    for key in ("clip", "reference_frame", "crosswalk", "signal", "model", "smoothing", "render"):
        assert key in site
    assert site["signal"]["illustrative"] is True
    assert "licence" in site["clip"] and "credit" in site["clip"]
    cw = site["crosswalk"]
    corners = np.array(cw["corners_px"], float)
    # scale check: the corners span length_m along x at about 46.8 px per metre (stripe pitch)
    span_px = np.mean([corners[2, 0] - corners[1, 0], corners[3, 0] - corners[0, 0]])
    assert span_px / cw["length_m"] == pytest.approx(46.8, rel=0.03)


def test_annotate_marks_people_on_the_crosswalk():
    from crosswalk.vision.demo import annotate

    site = yaml.safe_load(SITE.read_text())
    site["signal"]["timeline"] = TIMELINE
    L = site["crosswalk"]["length_m"]
    tracks = pd.DataFrame({
        "frame": [0, 0, 0, 0], "track_id": [1, 2, 3, 4], "cls": ["person", "person", "car", "person"],
        "t": [10.0] * 4, "gx": [5.0] * 4, "gy": [L - 5.0, -3.0, 10.0, 10.0],
        "speed_mps": [1.0, 1.0, 5.0, 6.0], "vy_mps": [1.0, 1.0, 5.0, 6.0],
    })
    a = annotate(tracks, site, 24.0).set_index("track_id")
    assert a.loc[1, "on_crosswalk"] and a.loc[1, "makes_it"] is True     # 5 m left, 10 s left
    assert not a.loc[2, "on_crosswalk"] and a.loc[2, "makes_it"] is None
    assert not a.loc[3, "on_crosswalk"]                                  # cars are not judged
    assert a.loc[4, "riding"] and a.loc[4, "makes_it"] is None           # a rider, not a walker
