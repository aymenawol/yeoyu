"""Run scenarios x controllers x seeds and write the results CSV and replay logs.

    python -m crosswalk.experiments --quick          # 3 scenarios x 5 controllers x 3 seeds, KR
    python -m crosswalk.experiments                  # full run (core + stretch + profiles + sweeps)
    python -m crosswalk.experiments --seeds 10 --no-sweeps --profiles KR

Outputs:
- results/results.csv: one row per run (columns in docs/contract.md).
- results/logs/<scenario>__<controller>__<profile>.json: a 180 s replay window
  for each scenario and controller (seed 1, KR), the same window for every
  controller of a scenario, chosen where the fixed and adaptive_A runs have the
  most events.
Every number comes from a run; nothing is filled in by hand.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from crosswalk.controller import CONTROLLERS, get_controller
from crosswalk.sim import load_scenarios, profile_for, scenario
from crosswalk.sim.runner import run
from crosswalk.sim.writers import event_log, pick_window, write_log, write_results

ROOT = Path(__file__).resolve().parents[2]
LOG_PROFILE, LOG_SEED = "KR", 1
SWEEP_SEEDS = 10


def _job(args: tuple) -> dict:
    """One run in a worker process. Returns the CSV row plus events for seed 1 (for window picking)."""
    scn, ctrl, prof, seed, override, label, window = args
    sc = scenario(scn)
    res = run(sc, get_controller(ctrl), profile_for(prof, sc, override), seed, log_window=window)
    row = {"scenario": label, "controller": ctrl, "profile": prof, "seed": seed, **res.metrics}
    out = {"row": row}
    if window is not None:
        meta = {"scenario": scn, "controller": ctrl, "profile": prof, "seed": seed,
                "crossing_length_m": float(sc["length_m"]), "dt": float(sc["dt"])}
        out["log"] = event_log(meta, res.ticks, res.events, window, res.summary)
    elif seed == LOG_SEED and prof == LOG_PROFILE and label == scn and ctrl in ("fixed", "adaptive_A"):
        out["events"] = res.events
    return out


def plan_runs(quick: bool, seeds: int, profiles: list[str], sweeps: bool, stretch: bool) -> tuple[list, list]:
    cfg = load_scenarios()
    names = list(cfg["quick"] if quick else cfg["core"] + (cfg["stretch"] if stretch else []))
    jobs = []
    for scn in names:
        for prof in profiles:
            for ctrl in CONTROLLERS:
                for seed in range(1, seeds + 1):
                    jobs.append((scn, ctrl, prof, seed, None, scn, None))
    if sweeps and not quick:
        for sw in cfg["sweeps"]:
            for value in sw["values"]:
                label = f"{sw['scenario']}@{sw['param']}={value}"
                for ctrl in sw["controllers"]:
                    for seed in range(1, min(seeds, SWEEP_SEEDS) + 1):
                        jobs.append((sw["scenario"], ctrl, LOG_PROFILE, seed, {sw["param"]: value}, label, None))
    return names, jobs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quick", action="store_true", help="3 scenarios x 5 controllers x 3 seeds, KR only")
    ap.add_argument("--seeds", type=int, default=None, help="seeds per cell (default 30, quick 3)")
    ap.add_argument("--profiles", nargs="+", default=None, help="default all three (quick: KR)")
    ap.add_argument("--no-sweeps", action="store_true")
    ap.add_argument("--no-stretch", action="store_true", help="skip event egress and emergency vehicle")
    ap.add_argument("--no-logs", action="store_true")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--out", type=Path, default=ROOT / "results")
    a = ap.parse_args(argv)

    seeds = a.seeds or (3 if a.quick else 30)
    profiles = a.profiles or (["KR"] if a.quick else ["KR", "US", "KR_PROTECTED"])
    if LOG_PROFILE not in profiles:
        profiles = [LOG_PROFILE] + profiles
    names, jobs = plan_runs(a.quick, seeds, profiles, not a.no_sweeps, not a.no_stretch)
    t0 = time.time()
    print(f"{len(jobs)} runs on {a.workers} workers", flush=True)
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        outs = list(pool.map(_job, jobs, chunksize=max(1, len(jobs) // (a.workers * 8))))
        rows = [o["row"] for o in outs]
        write_results(rows, a.out / "results.csv")
        print(f"wrote {a.out / 'results.csv'} ({len(rows)} rows) in {time.time() - t0:.1f} s", flush=True)

        if not a.no_logs:
            log_jobs = []
            for scn in names:
                evs = [e for o in outs if "events" in o and o["row"]["scenario"] == scn for e in o["events"]]
                window = pick_window(evs, float(scenario(scn)["duration_s"]))
                log_jobs += [(scn, ctrl, LOG_PROFILE, LOG_SEED, None, scn, window) for ctrl in CONTROLLERS]
            logs_dir = a.out / "logs"
            for o in pool.map(_job, log_jobs):
                m = o["log"]["meta"]
                write_log(o["log"], logs_dir / f"{m['scenario']}__{m['controller']}__{m['profile']}.json")
            print(f"wrote {len(log_jobs)} logs to {logs_dir}", flush=True)
    print(f"done in {time.time() - t0:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
