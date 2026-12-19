"""Charts and summary tables from an experiments results CSV.

    python -m crosswalk.report --results results/results.csv [--out results]

Reads one row per run (columns in docs/contract.md, Results CSV) and writes:

- ``headline.png``: stranded rate against mean vehicle delay, one panel per
  scenario, one point per controller (mean over seeds, 95% CI bars).
- ``scenario_<metric>.png``: per-scenario bars by controller for stranded rate,
  pedestrian wait, vehicle delay and returned green.
- ``profiles.png``: stranded rate and vehicle delay by controller for each
  timing profile (US, KR, KR_PROTECTED), averaged over scenarios.
- ``sensitivity_<param>.png``: only when sweep rows exist. A sweep row's
  scenario is named ``<scenario>@<param>=<value>`` (see DECISIONS.md).
- ``summary.csv``: the numbers behind every chart (mean, CI half-width, n).

Every number comes from the input CSV. Charts carry the CSV's name as source.
"""

from __future__ import annotations

import argparse
import math
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

COLUMNS = [
    "scenario", "controller", "profile", "seed", "peds", "stranded", "stranded_rate",
    "ped_wait_mean_s", "ped_wait_p95_s", "ped_wait_max_s", "veh_delay_mean_s",
    "veh_queue_max", "returned_green_s", "cycles", "cycles_extended", "cycles_cap_hit",
    "ext_mean_s",
]
CONTROLLERS = ["fixed", "actuated", "extend_only", "adaptive_A", "adaptive_B"]
PROFILES = ["US", "KR", "KR_PROTECTED"]
# Categorical slots in fixed order (dataviz reference palette, light mode).
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
OTHER = "#8a8a8a"
TEXT, TEXT_2, GRID = "#191919", "#666666", "#e6e6e6"
METRICS = {
    "stranded_rate": ("Stranded rate (%)", 100.0),
    "ped_wait_mean_s": ("Mean pedestrian wait (s)", 1.0),
    "veh_delay_mean_s": ("Mean vehicle delay (s)", 1.0),
    "returned_green_s": ("Returned green (s per run)", 1.0),
}
SWEEP = re.compile(r"^(?P<base>[^@]+)@(?P<param>[A-Za-z_][\w]*)=(?P<value>[-+0-9.eE]+)$")
# Two-sided 95% Student t critical values by degrees of freedom; 1.96 past 30.
_T95 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
        2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
        2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042]


class ResultsError(ValueError):
    """The results CSV does not match the contract."""


def t95(n: int) -> float:
    if n < 2:
        return float("nan")
    return _T95[n - 2] if n - 1 <= len(_T95) else 1.96


def load_results(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    if list(df.columns) != COLUMNS:
        missing = [c for c in COLUMNS if c not in df.columns]
        extra = [c for c in df.columns if c not in COLUMNS]
        raise ResultsError(
            f"{path}: columns must be exactly the contract's, in order. "
            f"Missing: {missing or 'none'}; unexpected: {extra or 'none'}."
        )
    if df.empty:
        raise ResultsError(f"{path}: no rows")
    df["scenario"] = df["scenario"].astype(str)
    sweep = df["scenario"].str.extract(SWEEP)
    df["base_scenario"] = sweep["base"].fillna(df["scenario"])
    df["sweep_param"] = sweep["param"]
    df["sweep_value"] = pd.to_numeric(sweep["value"])
    return df


def summarise(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Mean, 95% CI half-width and n for each metric, grouped by ``keys``."""
    rows = []
    for key, g in df.groupby(keys, sort=False, dropna=False):
        key = key if isinstance(key, tuple) else (key,)
        row = dict(zip(keys, key))
        row["n"] = len(g)
        for m in METRICS:
            vals = g[m].astype(float)
            row[f"{m}_mean"] = vals.mean()
            sd = vals.std(ddof=1) if len(vals) > 1 else float("nan")
            row[f"{m}_ci95"] = t95(len(vals)) * sd / math.sqrt(len(vals)) if len(vals) > 1 else float("nan")
        rows.append(row)
    return pd.DataFrame(rows)


def _ordered(values, order) -> list:
    present = list(dict.fromkeys(values))
    return [v for v in order if v in present] + [v for v in present if v not in order]


def _colour(name: str, order: list[str]) -> str:
    return SERIES[order.index(name)] if name in order and order.index(name) < len(SERIES) else OTHER


def _style(ax) -> None:
    ax.set_facecolor("white")
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#bdbdbd")
    ax.tick_params(colors=TEXT_2, labelsize=9)
    ax.xaxis.label.set_color(TEXT_2)
    ax.yaxis.label.set_color(TEXT_2)


def _finish(fig, title: str, source: str, out: Path) -> Path:
    fig.suptitle(title, x=0.01, ha="left", fontsize=13, fontweight="bold", color=TEXT)
    fig.text(0.01, 0.005, f"Source: {source}", fontsize=8, color=TEXT_2, ha="left", va="bottom")
    fig.savefig(out, dpi=150, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    return out


def _main_profile(df: pd.DataFrame) -> str:
    present = _ordered(df["profile"], PROFILES)
    return "KR" if "KR" in present else present[0]


def headline(base: pd.DataFrame, out_dir: Path, source: str) -> Path:
    profile = _main_profile(base)
    s = summarise(base[base["profile"] == profile], ["base_scenario", "controller"])
    scenarios = list(dict.fromkeys(s["base_scenario"]))
    ctrls = _ordered(s["controller"], CONTROLLERS)
    ncol = min(3, len(scenarios))
    nrow = math.ceil(len(scenarios) / ncol)
    fig, axes = plt.subplots(nrow, ncol, figsize=(4.6 * ncol, 3.8 * nrow), squeeze=False)
    pending = []
    for ax, sc in zip(axes.flat, scenarios):
        _style(ax)
        sub = s[s["base_scenario"] == sc]
        labels = []
        for c in ctrls:
            r = sub[sub["controller"] == c]
            if r.empty:
                continue
            r = r.iloc[0]
            x, y = r["veh_delay_mean_s_mean"], 100 * r["stranded_rate_mean"]
            xe, ye = r["veh_delay_mean_s_ci95"], 100 * r["stranded_rate_ci95"]
            col = _colour(c, CONTROLLERS)
            ax.errorbar(x, y, xerr=None if math.isnan(xe) else xe, yerr=None if math.isnan(ye) else ye,
                        fmt="o", ms=8, color=col, ecolor=col, elinewidth=1.2, capsize=0,
                        mec="white", mew=2, zorder=3)
            labels.append((x, y, c))
        ax.set_title(sc, fontsize=10, color=TEXT, loc="left")
        ax.set_xlabel("Mean vehicle delay (s)")
        ax.set_ylabel("Stranded rate (%)")
        ax.margins(x=0.25, y=0.2)
        ax.set_ylim(bottom=0)
        ax.set_xlim(left=max(0.0, ax.get_xlim()[0]))
        pending.append((ax, labels))
    for ax in list(axes.flat)[len(scenarios):]:
        ax.set_visible(False)
    handles = [plt.Line2D([], [], marker="o", ls="", color=_colour(c, CONTROLLERS), ms=8, label=c) for c in ctrls]
    fig.legend(handles=handles, loc="upper left", ncol=len(ctrls), frameon=False, fontsize=9,
               bbox_to_anchor=(0.0, 0.95))
    fig.tight_layout(rect=(0, 0.03, 1, 0.88))
    for ax, labels in pending:
        _place_labels(fig, ax, labels)
    n = int(s["n"].min())
    return _finish(fig, f"Stranded rate against vehicle delay ({profile} timing; lower-left is better)",
                   f"{source}; mean of {n}+ seeds per point, bars are 95% CI", out_dir / "headline.png")


def _place_labels(fig, ax, labels, step_px: float = 11.0) -> None:
    """Direct labels beside points, nudged up so no two overlap (distances in points)."""
    fig.canvas.draw()
    to_pt = lambda x, y: tuple(v * 72.0 / fig.dpi for v in ax.transData.transform((x, y)))  # noqa: E731
    markers = [to_pt(x, y) for x, y, _ in labels]
    boxes: list[tuple[float, float, float, float]] = []  # x0, y0, x1, y1 in points

    def clear(box):
        x0, y0, x1, y1 = box
        if any(x0 - 5 < mx < x1 + 5 and y0 - 5 < my < y1 + 5 for mx, my in markers):
            return False
        return not any(x0 < b[2] and b[0] < x1 and y0 < b[3] and b[1] < y1 for b in boxes)

    for x, y, text in sorted(labels, key=lambda r: (r[1], r[0])):
        px, py = to_pt(x, y)
        w, h = 4.7 * len(text), 10.0
        choice = None
        for k in range(12):
            dy = step_px * ((k + 1) // 2) * (1 if k % 2 else -1) if k else 0.0
            for dx in (9.0, -9.0 - w):
                box = (px + dx, py + dy - h / 2, px + dx + w, py + dy + h / 2)
                if clear(box):
                    choice = (dx, dy, box)
                    break
            if choice:
                break
        dx, dy, box = choice or (9.0, 0.0, (px + 9, py - h / 2, px + 9 + w, py + h / 2))
        boxes.append(box)
        leader = ({"arrowstyle": "-", "color": "#9a9a9a", "lw": 0.6, "shrinkA": 0, "shrinkB": 5}
                  if dy else None)
        ax.annotate(text, (x, y), xytext=(dx, dy), textcoords="offset points", fontsize=8, color=TEXT,
                    va="center", ha="left", arrowprops=leader)


def _grouped_bars(ax, s, groups, group_col, series, series_col, metric, scale, series_order):
    width = 0.8 / max(1, len(series))
    for j, name in enumerate(series):
        xs, ys, es = [], [], []
        for i, g in enumerate(groups):
            r = s[(s[group_col] == g) & (s[series_col] == name)]
            if r.empty:
                continue
            xs.append(i - 0.4 + width * (j + 0.5))
            ys.append(scale * r.iloc[0][f"{metric}_mean"])
            e = scale * r.iloc[0][f"{metric}_ci95"]
            es.append(0 if math.isnan(e) else e)
        ax.bar(xs, ys, width=width * 0.9, color=_colour(name, series_order), label=name,
               yerr=es if any(es) else None, error_kw={"elinewidth": 1, "ecolor": "#555555"}, zorder=3)
    ax.set_xticks(range(len(groups)), groups)
    ax.set_ylim(bottom=0)


def scenario_bars(base: pd.DataFrame, out_dir: Path, source: str) -> list[Path]:
    profile = _main_profile(base)
    s = summarise(base[base["profile"] == profile], ["base_scenario", "controller"])
    scenarios = list(dict.fromkeys(s["base_scenario"]))
    ctrls = _ordered(s["controller"], CONTROLLERS)
    paths = []
    for metric, (label, scale) in METRICS.items():
        fig, ax = plt.subplots(figsize=(max(6.0, 1.9 * len(scenarios) + 2), 4.0))
        _style(ax)
        ax.grid(axis="x", visible=False)
        _grouped_bars(ax, s, scenarios, "base_scenario", ctrls, "controller", metric, scale, CONTROLLERS)
        ax.set_ylabel(label)
        ax.legend(frameon=False, fontsize=9, ncol=len(ctrls), loc="upper left", bbox_to_anchor=(0, 1.12))
        fig.tight_layout(rect=(0, 0.03, 1, 0.92))
        paths.append(_finish(fig, f"{label.split(' (')[0]} by scenario ({profile} timing)",
                             f"{source}; bars are 95% CI over seeds", out_dir / f"scenario_{metric}.png"))
    return paths


def profiles_chart(base: pd.DataFrame, out_dir: Path, source: str) -> Path:
    # Mean over scenarios of each scenario's mean, so scenarios weigh equally.
    per = summarise(base, ["base_scenario", "controller", "profile"])
    s = per.groupby(["controller", "profile"], sort=False)[[f"{m}_mean" for m in METRICS]].mean().reset_index()
    for m in METRICS:
        s[f"{m}_ci95"] = float("nan")
    ctrls = _ordered(s["controller"], CONTROLLERS)
    profs = _ordered(s["profile"], PROFILES)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.0))
    for ax, metric in zip(axes, ["stranded_rate", "veh_delay_mean_s"]):
        _style(ax)
        ax.grid(axis="x", visible=False)
        label, scale = METRICS[metric]
        _grouped_bars(ax, s, ctrls, "controller", profs, "profile", metric, scale, PROFILES)
        ax.set_ylabel(label)
        ax.tick_params(axis="x", labelsize=8)
    axes[0].legend(frameon=False, fontsize=9, ncol=len(profs), loc="upper left", bbox_to_anchor=(0, 1.14))
    fig.tight_layout(rect=(0, 0.03, 1, 0.92))
    note = "" if len(profs) > 1 else f"; only {profs[0]} rows in this file"
    nsc = per["base_scenario"].nunique()
    return _finish(fig, "Timing profiles compared",
                   f"{source}; mean over {nsc} scenarios of the per-scenario mean{note}",
                   out_dir / "profiles.png")


def sensitivity(sweeps: pd.DataFrame, out_dir: Path, source: str) -> list[Path]:
    paths = []
    for param, g in sweeps.groupby("sweep_param", sort=True):
        s = summarise(g, ["controller", "sweep_value"]).sort_values("sweep_value")
        ctrls = _ordered(s["controller"], CONTROLLERS)
        fig, axes = plt.subplots(1, 2, figsize=(11, 4.0))
        for ax, metric in zip(axes, ["stranded_rate", "veh_delay_mean_s"]):
            _style(ax)
            label, scale = METRICS[metric]
            for c in ctrls:
                r = s[s["controller"] == c]
                col = _colour(c, CONTROLLERS)
                y = scale * r[f"{metric}_mean"]
                e = (scale * r[f"{metric}_ci95"]).fillna(0)
                ax.plot(r["sweep_value"], y, color=col, lw=2, marker="o", ms=6, mec="white", mew=1.5, label=c)
                ax.fill_between(r["sweep_value"], y - e, y + e, color=col, alpha=0.12, lw=0)
            ax.set_xlabel(param)
            ax.set_ylabel(label)
        axes[0].legend(frameon=False, fontsize=9, ncol=len(ctrls), loc="upper left", bbox_to_anchor=(0, 1.14))
        fig.tight_layout(rect=(0, 0.03, 1, 0.92))
        scen = ", ".join(dict.fromkeys(g["base_scenario"]))
        paths.append(_finish(fig, f"Sensitivity to {param} ({scen})",
                             f"{source}; shaded band is 95% CI over seeds",
                             out_dir / f"sensitivity_{param}.png"))
    return paths


def build_report(results: Path, out_dir: Path) -> list[Path]:
    df = load_results(results)
    out_dir.mkdir(parents=True, exist_ok=True)
    source = results.name
    base = df[df["sweep_param"].isna()]
    sweeps = df[df["sweep_param"].notna()]
    written: list[Path] = []
    if not base.empty:
        written.append(headline(base, out_dir, source))
        written += scenario_bars(base, out_dir, source)
        written.append(profiles_chart(base, out_dir, source))
        summary = summarise(base, ["base_scenario", "controller", "profile"]).rename(
            columns={"base_scenario": "scenario"})
        summary.to_csv(out_dir / "summary.csv", index=False, float_format="%.4f")
        written.append(out_dir / "summary.csv")
    if not sweeps.empty:
        written += sensitivity(sweeps, out_dir, source)
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--results", type=Path, required=True, help="results CSV (contract columns)")
    ap.add_argument("--out", type=Path, default=Path("results"), help="output folder (default: results)")
    args = ap.parse_args(argv)
    for p in build_report(args.results, args.out):
        print(f"wrote {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
