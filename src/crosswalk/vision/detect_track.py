"""Detect and track people and vehicles in a clip with Ultralytics YOLO (plan, Vision step 2).

Saves one row per box: frame, track_id, cls, conf, x1, y1, x2, y2 (pixels), and
reports processing frames per second.
"""

from __future__ import annotations

import time
from pathlib import Path

import pandas as pd

COCO_KEEP = {0: "person", 1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}


def _use_builtin_assignment() -> None:
    """Make ByteTrack use Ultralytics' own linear_sum_assignment instead of the `lap` package.

    `lap` is not in pyproject.toml (adding it is a contract change), and
    Ultralytics would otherwise try to pip-install it at run time.
    """
    from ultralytics.trackers.utils import matching

    matching.linear_assignment.__defaults__ = (False,)


def track_clip(video: Path, model_name: str, imgsz: int, conf: float, tracker: str = "bytetrack.yaml",
               device: str = "cpu", max_frames: int | None = None) -> tuple[pd.DataFrame, dict]:
    from ultralytics import YOLO

    _use_builtin_assignment()
    model = YOLO(model_name)
    rows, n = [], 0
    t0 = time.perf_counter()
    stream = model.track(source=str(video), stream=True, persist=True, imgsz=imgsz, conf=conf,
                         classes=list(COCO_KEEP), tracker=tracker, device=device, verbose=False)
    for frame, res in enumerate(stream):
        n += 1
        b = res.boxes
        if b is not None and b.id is not None:
            for (x1, y1, x2, y2), tid, c, p in zip(b.xyxy.tolist(), b.id.int().tolist(), b.cls.int().tolist(),
                                                    b.conf.tolist()):
                rows.append((frame, tid, COCO_KEEP.get(c, str(c)), round(p, 3),
                             round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)))
        if max_frames and n >= max_frames:
            break
    elapsed = time.perf_counter() - t0
    df = pd.DataFrame(rows, columns=["frame", "track_id", "cls", "conf", "x1", "y1", "x2", "y2"])
    stats = {"frames": n, "seconds": round(elapsed, 2), "fps": round(n / elapsed, 2) if elapsed else 0.0,
             "model": model_name, "imgsz": imgsz, "device": device}
    return df, stats
