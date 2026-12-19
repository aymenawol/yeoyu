"""Crosswalk fix report: which crossings need a physical change, and why.

    python -m crosswalk.fix_report [--results results/results.csv] [--controller adaptive_A] [--profile KR]

For each simulated scenario (sweep rows excluded), using the product
controller's runs: cap-hit rate = cycles where someone still needed time after
the extension budget was spent / pedestrian cycles. A scenario above the
threshold is flagged, with a suggested change by cause (docs/plan.md, Crosswalk
fix report):
- long crossing -> pedestrian refuge island or curb extensions
- high slow-walker share -> protection-zone timing (KR_PROTECTED)
Thresholds are in config/scenarios.yaml under fix_report. Writes
results/fix_report.csv ranked by cap-hit rate, then stranded rate.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from crosswalk.sim import load_scenarios, scenario
from crosswalk.sim.pedestrians import KINDS

ROOT = Path(__file__).resolve().parents[2]
SLOW = ("older", "mobility_aid")
COLUMNS = ["rank", "scenario", "length_m", "slow_walker_share", "runs", "cycles", "cap_hit_rate",
           "stranded_rate", "flagged", "suggested_change", "reason"]
assert all(k in KINDS for k in SLOW)


def slow_share(sc: dict) -> float:
    total = slow = 0.0
    for st in sc["peds"]:
        dur = float(st.get("end_s", sc["duration_s"])) - float(st.get("start_s", 0.0))
        people = float(st["rate_per_h"]) * dur / 3600.0
        mix_total = sum(st["mix"].values())
        total += people
        slow += people * sum(v for k, v in st["mix"].items() if k in SLOW) / mix_total
    return slow / total if total else 0.0


def build(results: pd.DataFrame, controller: str, profile: str, cfg: dict) -> pd.DataFrame:
    th = cfg["fix_report"]
    df = results[(results["controller"] == controller) & (results["profile"] == profile)
                 & ~results["scenario"].astype(str).str.contains("@")]
    if df.empty:
        raise SystemExit(f"no {controller} / {profile} rows in the results")
    rows = []
    for name, g in df.groupby("scenario", sort=False):
        sc = scenario(name, cfg)
        length, share = float(sc["length_m"]), slow_share(sc)
        cycles = int(g["cycles"].sum())
        cap_rate = g["cycles_cap_hit"].sum() / cycles if cycles else 0.0
        stranded = g["stranded"].sum() / g["peds"].sum() if g["peds"].sum() else 0.0
        flagged = cap_rate > th["cap_hit_rate"]
        changes, reasons = [], []
        if flagged and length >= th["long_crossing_m"]:
            changes.append("pedestrian refuge island or curb extensions")
            reasons.append(f"{length:g} m crossing hits the {cap_rate:.0%} cap-hit rate")
        if flagged and share >= th["slow_walker_share"]:
            changes.append("protection-zone timing (KR_PROTECTED)")
            reasons.append(f"{share:.0%} older or mobility-aid walkers")
        if flagged and not changes:
            changes.append("site review")
            reasons.append("cap reached often without a long crossing or many slow walkers "
                           "(late entrants or crowding)")
        if not flagged:
            reasons.append(f"cap-hit rate {cap_rate:.1%} is under the {th['cap_hit_rate']:.0%} threshold")
        rows.append({"scenario": name, "length_m": length, "slow_walker_share": round(share, 3),
                     "runs": len(g), "cycles": cycles, "cap_hit_rate": round(cap_rate, 4),
                     "stranded_rate": round(stranded, 4), "flagged": bool(flagged),
                     "suggested_change": "; ".join(changes) or "none",
                     "reason": "; ".join(reasons)})
    out = pd.DataFrame(rows).sort_values(["cap_hit_rate", "stranded_rate"], ascending=False)
    out.insert(0, "rank", range(1, len(out) + 1))
    return out[COLUMNS]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", type=Path, default=ROOT / "results" / "results.csv")
    ap.add_argument("--controller", default="adaptive_A")
    ap.add_argument("--profile", default="KR")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    out = a.out or a.results.parent / "fix_report.csv"
    report = build(pd.read_csv(a.results), a.controller, a.profile, load_scenarios())
    report.to_csv(out, index=False)
    with pd.option_context("display.width", 200, "display.max_colwidth", 60):
        print(report[["rank", "scenario", "cap_hit_rate", "stranded_rate", "flagged", "suggested_change"]]
              .to_string(index=False))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
