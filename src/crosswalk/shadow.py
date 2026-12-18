"""Shadow mode: run a controller over a recorded crossing and compare with the real signal.

    python -m crosswalk.shadow --recording 8_2_1 --controller adaptive_A [--profile KR]
        [--crosswalk W] [--start 300 --duration 180]

Reads the observation streams written by ``python -m crosswalk.data.sind load``
(``data/tracks/sind_<rec>_<crosswalk>.json``), feeds every tick to the
controller as an ``Observation``, and writes:

- ``results/logs/shadow_<rec>_<crosswalk>_<controller>_<profile>.json``: an event log
  (``source: shadow``) for a window of a few minutes, playable in the viewer
- ``results/shadow_summary.csv``: one row per recording, crosswalk, controller and
  profile over the whole recording

This is a counterfactual. Recorded people and vehicles do not react to the
shadow signal, so waits and vehicle delay in the log summary are the recorded
values, and "stranded" under the shadow signal means a recorded person who was
on the crosswalk when the shadow controller ended the pedestrian phase.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
from pathlib import Path

import numpy as np
import yaml

from crosswalk.types import Observation, PedState, Phase

ROOT = Path(__file__).resolve().parents[2]
TRACKS = ROOT / "data" / "tracks"
RESULTS = ROOT / "results"
PROFILES = ROOT / "config" / "profiles.yaml"
STUB = ROOT / "tests" / "stubs" / "stub_controller.py"
PED_PHASES = {"WALK", "CLEARANCE"}
SUMMARY_COLUMNS = [
    "recording", "crosswalk", "controller", "profile", "duration_s", "crossing_length_m",
    "recorded_walk_s", "shadow_walk_s", "recorded_ped_phases", "shadow_ped_phases",
    "extensions", "extension_s", "cap_reached", "early_returns", "returned_s",
    "recorded_stranded", "shadow_stranded", "stranded_covered", "phase_agreement",
]


def get_controller(name: str):
    """The engine's controller by name; the test stub until feat/engine merges."""
    try:
        from crosswalk.controller import get_controller as engine_get  # type: ignore[attr-defined]
    except ImportError:
        engine_get = None
    if engine_get is not None and name not in ("stub", "stub_fixed"):
        return engine_get(name)
    if name not in ("stub", "stub_fixed"):
        raise SystemExit(f"controller {name!r} is not available before feat/engine merges; use --controller stub")
    spec = importlib.util.spec_from_file_location("stub_controller", STUB)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.get_controller(name)


def load_profile(name: str, path: Path = PROFILES) -> dict:
    profiles = yaml.safe_load(path.read_text())
    if name not in profiles:
        raise SystemExit(f"profile {name!r} not in {path}")
    return profiles[name]


def to_observation(tick: dict, health: float) -> Observation:
    peds = tuple(PedState(id=p["id"], zone=p["zone"], pos_m=p["pos_m"], lat_m=p["lat_m"],
                          speed_mps=p["speed_mps"], wait_s=p["wait_s"], kind=p["kind"]) for p in tick["peds"])
    return Observation(t=tick["t"], peds=peds, veh_queue=tick["veh_queue"], detection_health=health,
                       emergency=False)


def _stranded_at(tick: dict) -> set[int]:
    return {p["id"] for p in tick["peds"] if p["zone"] == "crosswalk"}


def run(stream: dict, controller, profile: dict, profile_name: str) -> dict:
    """Step the controller over every tick. Returns per-tick commands, events and counts."""
    meta = stream["meta"]
    dt, L = float(meta["dt"]), float(meta["crossing_length_m"])
    controller.reset(profile, L)
    ticks = stream["ticks"]
    cmds, events = [], []
    prev, prev_ext = None, 0.0
    shadow_stranded, recorded_stranded = set(), set()
    counts = {"extensions": 0, "extension_s": 0.0, "cap_reached": 0, "early_returns": 0, "returned_s": 0.0,
              "shadow_ped_phases": 0, "recorded_ped_phases": 0, "agree": 0}
    prev_rec = None
    for tick in ticks:
        cmd = controller.step(to_observation(tick, meta.get("detection_health", 1.0)), dt)
        phase = cmd.phase.value if isinstance(cmd.phase, Phase) else str(cmd.phase)
        t = tick["t"]
        reason = cmd.reason
        if cmd.extension_used_s < prev_ext - 1e-9:  # new cycle
            prev_ext = 0.0
        if cmd.extension_used_s > prev_ext + 1e-9:
            add = cmd.extension_used_s - prev_ext
            counts["extensions"] += 1
            counts["extension_s"] += add
            events.append({"t": t, "kind": "extension", "value_s": round(add, 2),
                           "reason": reason or f"walk extended by {add:.1f} s"})
            if cmd.extension_used_s >= float(profile["ext_max_s"]) - 1e-9:
                counts["cap_reached"] += 1
                events.append({"t": t, "kind": "cap_reached", "value_s": round(cmd.extension_used_s, 2),
                               "reason": f"extension cap {profile['ext_max_s']} s reached"})
        prev_ext = cmd.extension_used_s
        if prev is not None and phase != prev["phase"]:
            if prev["phase"] == "WALK" and prev["time_left_s"] > dt + 1e-6:
                counts["early_returns"] += 1
                counts["returned_s"] += prev["time_left_s"]
                events.append({"t": t, "kind": "early_return", "value_s": round(prev["time_left_s"], 2),
                               "reason": reason or "walk ended early"})
            if phase in PED_PHASES and prev["phase"] not in PED_PHASES:
                counts["shadow_ped_phases"] += 1
            if prev["phase"] == "CLEARANCE" and phase not in PED_PHASES:
                caught = _stranded_at(tick)
                for pid in sorted(caught - shadow_stranded):
                    events.append({"t": t, "kind": "stranded",
                                   "reason": f"ped {pid} still on the crosswalk when the walk phase ended"})
                shadow_stranded |= caught
        if "fallback" in reason.lower():
            events.append({"t": t, "kind": "fallback", "reason": reason})
        rec = tick["recorded_phase"]
        if prev_rec is not None and rec != prev_rec:
            if rec in PED_PHASES and prev_rec not in PED_PHASES:
                counts["recorded_ped_phases"] += 1
            if prev_rec == "CLEARANCE" and rec not in PED_PHASES:
                recorded_stranded |= _stranded_at(tick)
        prev_rec = rec
        counts["agree"] += (phase in PED_PHASES) == (rec in PED_PHASES)
        cmds.append({"phase": phase, "time_left_s": max(0.0, float(cmd.time_left_s))})
        prev = cmds[-1]
    n = len(ticks)
    summary = {
        "crosswalk": meta["crosswalk"], "controller": controller.name, "profile": profile_name,
        "duration_s": round(n * dt, 1), "crossing_length_m": L,
        "recorded_walk_s": round(dt * sum(t["recorded_phase"] == "WALK" for t in ticks), 1),
        "shadow_walk_s": round(dt * sum(c["phase"] == "WALK" for c in cmds), 1),
        "recorded_ped_phases": counts["recorded_ped_phases"], "shadow_ped_phases": counts["shadow_ped_phases"],
        "extensions": counts["extensions"], "extension_s": round(counts["extension_s"], 1),
        "cap_reached": counts["cap_reached"], "early_returns": counts["early_returns"],
        "returned_s": round(counts["returned_s"], 1),
        "recorded_stranded": len(recorded_stranded), "shadow_stranded": len(shadow_stranded),
        "stranded_covered": len(recorded_stranded - shadow_stranded),
        "phase_agreement": round(counts["agree"] / n, 4) if n else 0.0,
    }
    return {"commands": cmds, "events": events, "summary": summary}


def busiest_window(stream: dict, duration_s: float) -> float:
    """Start time of the window with the most pedestrian-in-crosswalk ticks."""
    t = np.array([tk["t"] for tk in stream["ticks"]])
    busy = np.array([any(p["zone"] == "crosswalk" for p in tk["peds"]) for tk in stream["ticks"]], float)
    if not busy.any():
        return float(t[0])
    csum = np.concatenate([[0.0], np.cumsum(busy)])
    best, best_start = -1.0, float(t[0])
    for start in np.arange(t[0], max(t[0], t[-1] - duration_s) + 1e-9, 10.0):
        i, j = np.searchsorted(t, start), np.searchsorted(t, start + duration_s)
        if csum[j] - csum[i] > best:
            best, best_start = csum[j] - csum[i], float(start)
    return best_start


def _recorded_veh_delay(ticks: list[dict], dt: float) -> float:
    """Mean seconds each approaching vehicle spent below 1 m/s within 40 m before the crosswalk."""
    delay: dict[int, float] = {}
    for tk in ticks:
        for v in tk["vehicles"]:
            if -40.0 <= v["pos_m"] < 0:
                delay.setdefault(v["id"], 0.0)
                if v["speed_mps"] < 1.0:
                    delay[v["id"]] += dt
    return float(np.mean(list(delay.values()))) if delay else 0.0


def event_log(stream: dict, result: dict, recording: str, start: float, duration: float) -> dict:
    meta, dt = stream["meta"], float(stream["meta"]["dt"])
    keep = [i for i, tk in enumerate(stream["ticks"]) if start - 1e-9 <= tk["t"] < start + duration]
    ticks = []
    for i in keep:
        tk, cmd = stream["ticks"][i], result["commands"][i]
        ticks.append({
            "t": tk["t"], "phase": cmd["phase"], "time_left_s": round(cmd["time_left_s"], 2),
            "veh_queue": tk["veh_queue"],
            "peds": [{k: p[k] for k in ("id", "zone", "pos_m", "lat_m", "speed_mps", "kind")} for p in tk["peds"]],
            "vehicles": tk["vehicles"],
        })
    t0, t1 = (ticks[0]["t"], ticks[-1]["t"]) if ticks else (start, start)
    events = [e for e in result["events"] if t0 <= e["t"] <= t1]
    raw = [stream["ticks"][i] for i in keep]
    crossed = {p["id"] for tk in raw for p in tk["peds"] if p["zone"] == "crosswalk"}
    waits: dict[int, float] = {}
    for tk in raw:
        for p in tk["peds"]:
            waits[p["id"]] = max(waits.get(p["id"], 0.0), p["wait_s"])
    waited = [w for pid, w in waits.items() if pid in crossed]
    s = result["summary"]
    return {
        "meta": {"schema_version": 1, "source": "shadow", "scenario": f"sind_{recording}_{meta['crosswalk']}",
                 "controller": s["controller"], "profile": s["profile"], "seed": 0,
                 "crossing_length_m": float(meta["crossing_length_m"]), "dt": dt},
        "ticks": ticks,
        "events": events,
        "summary": {"peds": len(crossed), "stranded": sum(e["kind"] == "stranded" for e in events),
                    "ped_wait_mean_s": round(float(np.mean(waited)) if waited else 0.0, 1),
                    "veh_delay_mean_s": round(_recorded_veh_delay(raw, dt), 1),
                    "returned_green_s": round(sum(e.get("value_s", 0.0) for e in events
                                                  if e["kind"] == "early_return"), 1)},
    }


def write_summary(rows: list[dict], path: Path) -> None:
    """Replace rows with the same key, keep the rest."""
    key = lambda r: (str(r["recording"]), r["crosswalk"], r["controller"], r["profile"])  # noqa: E731
    old = []
    if path.exists():
        with path.open(newline="") as f:
            old = [r for r in csv.DictReader(f)]
    new_keys = {key(r) for r in rows}
    merged = [r for r in old if key(r) not in new_keys] + rows
    merged.sort(key=key)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SUMMARY_COLUMNS)
        w.writeheader()
        for r in merged:
            w.writerow({c: r[c] for c in SUMMARY_COLUMNS})


def shadow(recording: str, controller_name: str, profile_name: str = "KR", crosswalks: list[str] | None = None,
           start: float | None = None, duration: float = 180.0, tracks: Path = TRACKS,
           results: Path = RESULTS) -> list[Path]:
    paths = sorted(tracks.glob(f"sind_{recording}_*.json"))
    if crosswalks:
        paths = [p for p in paths if p.stem.rsplit("_", 1)[1] in crosswalks]
    if not paths:
        raise SystemExit(f"no streams for {recording} in {tracks}; run: python -m crosswalk.data.sind load")
    profile = load_profile(profile_name)
    (results / "logs").mkdir(parents=True, exist_ok=True)
    rows, written = [], []
    for p in paths:
        stream = json.loads(p.read_text())
        ctrl = get_controller(controller_name)
        res = run(stream, ctrl, profile, profile_name)
        s0 = busiest_window(stream, duration) if start is None else start
        log = event_log(stream, res, recording, s0, duration)
        out = results / "logs" / f"shadow_{recording}_{stream['meta']['crosswalk']}_{ctrl.name}_{profile_name}.json"
        out.write_text(json.dumps(log, separators=(",", ":")))
        written.append(out)
        rows.append({"recording": recording, **res["summary"]})
    sp = results / "shadow_summary.csv"
    write_summary(rows, sp)
    written.append(sp)
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Shadow mode over a recorded crossing")
    ap.add_argument("--recording", required=True)
    ap.add_argument("--controller", required=True, help="controller name, or 'stub' before the merge")
    ap.add_argument("--profile", default="KR", choices=["US", "KR", "KR_PROTECTED"])
    ap.add_argument("--crosswalk", action="append", help="crosswalk name (repeatable); default all")
    ap.add_argument("--start", type=float, help="log window start (s); default the busiest window")
    ap.add_argument("--duration", type=float, default=180.0, help="log window length (s)")
    args = ap.parse_args(argv)
    for p in shadow(args.recording, args.controller, args.profile, args.crosswalk, args.start, args.duration):
        print(f"wrote {p.relative_to(ROOT) if p.is_relative_to(ROOT) else p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
