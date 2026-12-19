"""Writers for the two contract outputs: the results CSV and the event log (docs/contract.md)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

RESULT_COLUMNS = [
    "scenario", "controller", "profile", "seed", "peds", "stranded", "stranded_rate",
    "ped_wait_mean_s", "ped_wait_p95_s", "ped_wait_max_s", "veh_delay_mean_s",
    "veh_queue_max", "returned_green_s", "cycles", "cycles_extended", "cycles_cap_hit",
    "ext_mean_s",
]
LOG_WINDOW_S = 180.0
EVENT_WEIGHT = {"stranded": 10, "cap_reached": 4, "preemption": 6, "fallback": 6, "early_return": 3,
                "extension": 2, "group_served": 1, "phase_skipped": 1}


def write_results(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=RESULT_COLUMNS, extrasaction="raise")
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in RESULT_COLUMNS})


def pick_window(events: list[dict], duration_s: float, length_s: float = LOG_WINDOW_S,
                step_s: float = 10.0) -> tuple[float, float]:
    """The window with the most weighted events, so the replay shows the controllers at work."""
    best, best_start = -1.0, 0.0
    start = 0.0
    while start + length_s <= duration_s + 1e-9:
        score = sum(EVENT_WEIGHT.get(e["kind"], 0) for e in events if start <= e["t"] < start + length_s)
        if score > best:
            best, best_start = score, start
        start += step_s
    return best_start, best_start + length_s


def event_log(meta: dict, ticks: list[dict], events: list[dict], window: tuple[float, float],
              summary: dict) -> dict:
    """Assemble a schema-valid log. Ticks and events cover the window; the summary covers the whole run."""
    a, b = window
    return {
        "meta": {"schema_version": 1, "source": "sim", **meta},
        "ticks": ticks,
        "events": [e for e in events if a <= e["t"] < b],
        "summary": {k: (int(v) if k in ("peds", "stranded") else float(max(v, 0.0))) for k, v in summary.items()},
    }


def write_log(log: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(log, separators=(",", ":")), encoding="utf-8")
