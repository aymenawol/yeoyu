"""Camera demo: annotated video of who will make it across (plan, Vision pipeline step 7).

    python -m crosswalk.vision.demo --site config/sites/pexels_30935166.yaml [--reuse] [--max-frames N]

Steps: detect and track people and vehicles (YOLO26 + ByteTrack), register each
frame to the reference frame (the drone pans), map feet to metres with the
crosswalk homography, smooth, then for each person on the crosswalk compare the
time they need to reach the curb with the time left in the pedestrian phase.

Writes ``demo/annotated_<clip>.mp4`` and three stills (git-ignored),
``data/tracks/vision_<clip>_*.csv`` (boxes and ground tracks) and appends the
measured frames per second to ``results/vision_fps.csv``.

Demo only: the clip has no signal data, so the timing is illustrative and the
video says so on every frame.
"""

from __future__ import annotations

import argparse
import csv
import os
import platform
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from crosswalk.vision.calibrate import apply, crosswalk_homography
from crosswalk.vision.events import ped_phase_left, verdict
from crosswalk.vision.speed import ground_tracks

ROOT = Path(__file__).resolve().parents[3]
GREEN, RED, GREY, AMBER, WHITE = (60, 170, 40), (40, 40, 220), (170, 170, 170), (0, 170, 240), (255, 255, 255)


def load_site(path: Path) -> dict:
    return yaml.safe_load(path.read_text())


def frame_homographies(site: dict, motion: np.ndarray) -> np.ndarray:
    """Per-frame pixel->metre homographies: H_ref @ M_k."""
    cw = site["crosswalk"]
    h_ref, _ = crosswalk_homography(np.array(cw["corners_px"], float), cw["width_m"], cw["length_m"])
    return np.stack([h_ref @ m for m in motion])


def annotate(tracks: pd.DataFrame, site: dict, fps: float) -> pd.DataFrame:
    """Add on_crosswalk, left_s, needed_s, remaining_m and makes_it for people."""
    cw, sm = site["crosswalk"], site["smoothing"]
    L, W = cw["length_m"], cw["width_m"]
    df = tracks.copy()
    person = df["cls"] == "person"
    df["on_crosswalk"] = person & df["gx"].between(-0.5, W + 0.5) & df["gy"].between(0, L)
    timeline = site["signal"]["timeline"]
    df["left_s"] = [ped_phase_left(t, timeline) for t in df["t"]]
    df["riding"] = df["on_crosswalk"] & (df["speed_mps"] > sm.get("max_walk_mps", np.inf))
    vs = [verdict(r.gy, r.vy_mps, r.speed_mps, L, None if pd.isna(r.left_s) else r.left_s,
                  sm["speed_floor_mps"]) if r.on_crosswalk and not r.riding else None
          for r in df.itertuples()]
    df["remaining_m"] = [v.remaining_m if v else np.nan for v in vs]
    df["needed_s"] = [v.needed_s if v else np.nan for v in vs]
    df["makes_it"] = [v.makes_it if v else None for v in vs]
    return df


def render(video: Path, out: Path, site: dict, motion: np.ndarray, boxes: pd.DataFrame, ann: pd.DataFrame,
           stats: dict, stills: list[int], max_frames: int | None = None) -> dict:
    import cv2

    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS)
    w0, h0 = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    s = site["render"]["out_width_px"] / w0
    size = (int(round(w0 * s)), int(round(h0 * s)))
    out.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
    corners = np.array(site["crosswalk"]["corners_px"], float)
    timeline = site["signal"]["timeline"]
    by_frame = {f: g for f, g in ann.groupby("frame")}
    raw_by_frame = {f: g for f, g in boxes.groupby("frame")}
    font = cv2.FONT_HERSHEY_SIMPLEX
    counts = {"frames": 0, "max_on_crosswalk": 0, "frames_with_late": 0}
    k = 0
    t0 = time.perf_counter()
    while True:
        ok, img = cap.read()
        if not ok or (max_frames and k >= max_frames) or k >= len(motion):
            break
        t = k / fps
        frame = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
        poly = apply(np.linalg.inv(motion[k]), corners) * s
        cv2.polylines(frame, [poly.astype(np.int32)], True, (255, 220, 0), 2, cv2.LINE_AA)
        tracked = set()
        g = by_frame.get(k)
        n_on, n_late = 0, 0
        if g is not None:
            for r in g.itertuples():
                tracked.add(r.track_id)
                x1, y1, x2, y2 = (int(v * s) for v in (r.x1, r.y1, r.x2, r.y2))
                if r.cls != "person":
                    cv2.rectangle(frame, (x1, y1), (x2, y2), GREY, 1, cv2.LINE_AA)
                    continue
                if not r.on_crosswalk:
                    cv2.rectangle(frame, (x1, y1), (x2, y2), WHITE, 1, cv2.LINE_AA)
                    continue
                n_on += 1
                col = GREY if r.makes_it is None else (GREEN if r.makes_it else RED)
                n_late += r.makes_it is False
                cv2.rectangle(frame, (x1, y1), (x2, y2), col, 2, cv2.LINE_AA)
                label = f"{r.speed_mps:.1f} m/s"
                (tw, th), _ = cv2.getTextSize(label, font, 0.45, 1)
                cv2.rectangle(frame, (x1, y1 - th - 6), (x1 + tw + 6, y1), (25, 25, 25), -1)
                cv2.putText(frame, label, (x1 + 3, y1 - 4), font, 0.45, WHITE, 1, cv2.LINE_AA)
                if r.left_s is not None and not np.isnan(r.left_s):
                    bw, by = 54, y2 + 4
                    frac = min(1.0, r.needed_s / max(r.left_s, 1e-6))
                    cv2.rectangle(frame, (x1, by), (x1 + bw, by + 6), (60, 60, 60), -1)
                    cv2.rectangle(frame, (x1, by), (x1 + int(bw * frac), by + 6), col, -1)
        rg = raw_by_frame.get(k)
        if rg is not None:  # tracks too short to smooth: thin outline only
            for r in rg[~rg.track_id.isin(tracked)].itertuples():
                x1, y1, x2, y2 = (int(v * s) for v in (r.x1, r.y1, r.x2, r.y2))
                cv2.rectangle(frame, (x1, y1), (x2, y2), WHITE if r.cls == "person" else GREY, 1, cv2.LINE_AA)
        left = ped_phase_left(t, timeline)
        hud = [
            ("Will they make it across?", 0.9, 2),
            (f"Pedestrian phase left: {left:.1f} s" if left is not None else "Pedestrian phase: ended", 0.7, 2),
            (f"On the crosswalk: {n_on}   will not make it: {n_late}", 0.7, 2),
            ("Signal timing ILLUSTRATIVE (no signal data in this clip)", 0.55, 1),
            (f"{stats['model_label']} + ByteTrack on {stats['device']}: {stats['fps']:.1f} frames/s", 0.55, 1),
        ]
        y = 34
        cv2.rectangle(frame, (12, 8), (760, 8 + 30 * len(hud) + 14), (20, 20, 20), -1)
        for text, scale, thick in hud:
            cv2.putText(frame, text, (24, y), font, scale, WHITE, thick, cv2.LINE_AA)
            y += 30
        foot = f"{site['clip']['credit']}. Demo only: speeds use an assumed 1.0 m stripe pitch. Bar = time needed / time left."
        cv2.rectangle(frame, (0, size[1] - 30), (size[0], size[1]), (20, 20, 20), -1)
        cv2.putText(frame, foot, (12, size[1] - 10), font, 0.5, WHITE, 1, cv2.LINE_AA)
        writer.write(frame)
        if k in stills:
            cv2.imwrite(str(out.with_name(f"{out.stem}_t{t:04.1f}s.png")), frame)
        counts["frames"] += 1
        counts["max_on_crosswalk"] = max(counts["max_on_crosswalk"], n_on)
        counts["frames_with_late"] += n_late > 0
        k += 1
    writer.release()
    cap.release()
    counts["render_s"] = round(time.perf_counter() - t0, 2)
    return counts


def record_fps(row: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)


def run(site_path: Path, reuse: bool = False, max_frames: int | None = None) -> dict:
    from crosswalk.vision.stabilize import camera_motion

    site = load_site(site_path)
    clip = site["clip"]
    video = ROOT / clip["file"]
    if not video.exists():
        raise SystemExit(f"{video} missing; download it from {clip['download']}")
    m = site["model"]
    max_frames = max_frames or site["render"].get("max_frames")
    tracks_dir = ROOT / "data" / "tracks"
    tracks_dir.mkdir(parents=True, exist_ok=True)
    boxes_csv = tracks_dir / f"vision_{clip['id']}_boxes.csv"
    motion_npy = tracks_dir / f"vision_{clip['id']}_motion.npy"
    fps = float(clip["fps"])
    if reuse and boxes_csv.exists() and motion_npy.exists():
        boxes, motion = pd.read_csv(boxes_csv), np.load(motion_npy)
        prev = pd.read_csv(ROOT / "results" / "vision_fps.csv").iloc[-1].to_dict()
        det = {"frames": int(prev["frames"]), "seconds": float(prev["detect_track_s"]), "fps": float(prev["detect_track_fps"])}
        reg_s = float(prev["register_s"])
    else:
        from crosswalk.vision.detect_track import track_clip

        weights = ROOT / m["weights"]
        weights.parent.mkdir(parents=True, exist_ok=True)
        cwd = os.getcwd()
        os.chdir(weights.parent)  # Ultralytics downloads missing weights into the working directory
        try:
            boxes, det = track_clip(video, weights.name, m["imgsz"], m["conf"], m["tracker"], m["device"], max_frames)
        finally:
            os.chdir(cwd)
        t0 = time.perf_counter()
        motion, inliers = camera_motion(video, site["reference_frame"], max_frames=max_frames)
        reg_s = round(time.perf_counter() - t0, 2)
        boxes.to_csv(boxes_csv, index=False)
        np.save(motion_npy, motion)
    homs = frame_homographies(site, motion)
    sm = site["smoothing"]
    boxes = boxes[boxes["frame"] < len(motion)]
    tracks = ground_tracks(boxes, homs, fps, sm["median_s"], sm["speed_window_s"], sm["min_track_s"])
    ann = annotate(tracks, site, fps)
    ann.to_csv(tracks_dir / f"vision_{clip['id']}_ground.csv", index=False, float_format="%.3f")
    out = ROOT / "demo" / f"annotated_{clip['id']}.mp4"
    label = Path(m["weights"]).stem.upper().replace("YOLO", "YOLO")
    stats = {"model_label": label, "device": m["device"].upper(), "fps": det["fps"]}
    n = len(motion)
    counts = render(video, out, site, motion, boxes, ann, stats, stills=[int(n * 0.25), int(n * 0.5), n - 1],
                    max_frames=max_frames)
    person = ann[ann.cls == "person"]
    row = {
        "date": date.today().isoformat(), "clip": clip["id"], "model": Path(m["weights"]).name, "imgsz": m["imgsz"],
        "device": m["device"], "cpu": platform.processor() or platform.machine(), "threads": os.cpu_count(),
        "frames": det["frames"], "detect_track_s": det["seconds"], "detect_track_fps": det["fps"],
        "register_s": reg_s, "render_s": counts["render_s"],
        "end_to_end_fps": round(det["frames"] / (det["seconds"] + reg_s + counts["render_s"]), 2),
        "person_tracks": int(boxes[boxes.cls == "person"]["track_id"].nunique()),
        "person_tracks_kept": int(person["track_id"].nunique()),
        "crosswalk_tracks": int(person[person.on_crosswalk]["track_id"].nunique()),
        "max_on_crosswalk": counts["max_on_crosswalk"],
    }
    if not reuse:  # a reuse run measures no detection, so it adds no row
        record_fps(row, ROOT / "results" / "vision_fps.csv")
    return {"out": out, "row": row}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Annotated camera demo")
    ap.add_argument("--site", type=Path, default=ROOT / "config" / "sites" / "pexels_30935166.yaml")
    ap.add_argument("--reuse", action="store_true", help="reuse saved boxes and camera motion")
    ap.add_argument("--max-frames", type=int)
    args = ap.parse_args(argv)
    res = run(args.site, args.reuse, args.max_frames)
    print(f"wrote {res['out'].relative_to(ROOT)}")
    for k, v in res["row"].items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
