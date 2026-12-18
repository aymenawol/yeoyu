"""SinD loader: one recording -> crossings table, observation stream, recorded phases.

SinD (github.com/SOTIF-AVLab/SinD, Xu et al., ITSC 2022) is drone trajectories
at signalised intersections in China, about 10 Hz, metres in a local ground
frame, with a traffic-light state table. Licence: modified CC0, no commercial
use. The public v1.0 sample recording Tianjin 8_2_1 is used here.

    python -m crosswalk.data.sind download                      # sample recording into data/raw/sind
    python -m crosswalk.data.sind geometry                      # crosswalks from the Lanelet2 map (YAML)
    python -m crosswalk.data.sind load --site config/sites/sind_tianjin.yaml --recording 8_2_1
    python -m crosswalk.data.sind check --recording 8_2_1 --n 10

``load`` writes:

- ``data/tracks/sind_<rec>_crossings.csv``: one row per completed crossing
- ``data/tracks/sind_<rec>_<crosswalk>.json``: per-tick observation stream with the
  recorded signal phase, ready for shadow mode
- ``results/observations_sind.csv``: speeds, stranded, late entries and
  empty-phase seconds per crosswalk and overall

Pedestrian signals are not in SinD. The pedestrian phase is taken from the
vehicle light that runs parallel to each crosswalk (see DECISIONS.md).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from crosswalk.data.crossings import Crosswalk, ZoneRules, extract_crossings, ped_states

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data" / "raw" / "sind"
TRACKS = ROOT / "data" / "tracks"
RESULTS = ROOT / "results"
SITE = ROOT / "config" / "sites" / "sind_tianjin.yaml"

# Lanelet2 maps store a local frame as lat/lon around (0, 0). Metres per degree at
# the equator on WGS84; within 0.2% of the UTM projection over this 60 m site.
M_PER_DEG_LON = 111_319.49
M_PER_DEG_LAT = 110_574.28
RED, GREEN, YELLOW = 0, 1, 3
SAMPLE_FILES = ["Ped_smoothed_tracks.csv", "Veh_smoothed_tracks.csv", "TrafficLight_8_2_1.csv",
                "Ped_tracks_meta.csv", "Veh_tracks_meta.csv", "recording_metas.csv"]
MEDIA = "https://media.githubusercontent.com/media/SOTIF-AVLab/SinD/main/Data/Tianjin/8_2_1"
RAWGH = "https://raw.githubusercontent.com/SOTIF-AVLab/SinD/main"


# ---------- files ----------

def download(dest: Path = RAW) -> None:
    """Fetch the public sample recording Tianjin 8_2_1 (about 42 MB) with curl."""
    rec = dest / "Tianjin" / "8_2_1"
    rec.mkdir(parents=True, exist_ok=True)
    jobs = [(f"{MEDIA}/{f}", rec / f) for f in SAMPLE_FILES] + [
        (f"{RAWGH}/Data/Tianjin/map_relink_law_save.osm", dest / "Tianjin" / "map_relink_law_save.osm"),
        (f"{RAWGH}/LICENSE", dest / "LICENSE"),
        (f"{RAWGH}/Format.md", dest / "Format.md"),
    ]
    for url, path in jobs:
        if not path.exists() or path.stat().st_size == 0:
            subprocess.run(["curl", "-sfL", "-o", str(path), url], check=True)
        print(f"{path.relative_to(ROOT)}  {path.stat().st_size:,} B")


def recording_dir(recording: str, raw: Path = RAW) -> Path:
    hits = [p for p in raw.glob(f"*/{recording}") if p.is_dir()]
    if not hits:
        raise FileNotFoundError(f"recording {recording} not under {raw}; run: python -m crosswalk.data.sind download")
    return hits[0]


def load_lights(rec_dir: Path) -> pd.DataFrame:
    """Light state changes: t_s plus one int column per light (1..8). 0 red, 1 green, 3 yellow."""
    path = next(rec_dir.glob("TrafficLight*.csv"))
    df = pd.read_csv(path)
    out = pd.DataFrame({"t_s": df["timestamp(ms)"] / 1000.0})
    for c in df.columns:
        m = re.fullmatch(r"Traffic light (\d+)", c.strip())
        if m:
            out[int(m.group(1))] = df[c].astype(int)
    return out.sort_values("t_s").reset_index(drop=True)


def static_track_ids(df: pd.DataFrame, max_displacement_m: float) -> list[int]:
    """Tracks that never move more than ``max_displacement_m`` from where they start."""
    first = df.groupby("id")[["x", "y"]].transform("first")
    disp = np.hypot(df["x"] - first["x"], df["y"] - first["y"])
    worst = disp.groupby(df["id"]).max()
    return sorted(int(i) for i in worst[worst < max_displacement_m].index)


def load_peds(rec_dir: Path, static_max_displacement_m: float | None = None) -> pd.DataFrame:
    """Pedestrian samples with t (s), integer id and 1 s smoothed speed.

    Tracks that never move further than ``static_max_displacement_m`` are dropped
    (people standing all along, not waiting to cross); see ``df.attrs['static_ids']``.
    """
    df = pd.read_csv(rec_dir / "Ped_smoothed_tracks.csv")
    df["t"] = df["timestamp_ms"] / 1000.0
    df["id"] = df["track_id"].astype(str).str.extract(r"(\d+)")[0].astype(int)
    static = static_track_ids(df, static_max_displacement_m) if static_max_displacement_m else []
    df = df[~df["id"].isin(static)].copy()
    df["speed_raw"] = np.hypot(df["vx"], df["vy"])
    df = df.sort_values(["id", "t"])
    # 1 s centred rolling mean: the contract's "smoothed" speed
    df["speed_mps"] = df.groupby("id")["speed_raw"].transform(
        lambda v: v.rolling(11, center=True, min_periods=1).mean())
    df = df.reset_index(drop=True)
    df.attrs["static_ids"] = static
    return df


def load_vehicles(rec_dir: Path) -> pd.DataFrame:
    df = pd.read_csv(rec_dir / "Veh_smoothed_tracks.csv",
                     usecols=["track_id", "frame_id", "timestamp_ms", "agent_type", "x", "y", "vx", "vy"])
    df["t"] = df["timestamp_ms"] / 1000.0
    df["id"] = df["track_id"].astype(str).str.extract(r"(\d+)")[0].astype(int)
    df["speed_mps"] = np.hypot(df["vx"], df["vy"])
    return df


def recording_meta(rec_dir: Path) -> dict:
    df = pd.read_csv(rec_dir / "recording_metas.csv")
    row = df.iloc[0].to_dict()
    return {k.strip(): (v.item() if hasattr(v, "item") else v) for k, v in row.items()}


# ---------- map and site ----------

def crosswalks_from_osm(osm: Path) -> list[dict]:
    """Crosswalk strips (subtype=crosswalk lanelets) from a SinD Lanelet2 map, in metres."""
    root = ET.parse(osm).getroot()
    nodes = {n.get("id"): (float(n.get("lon")) * M_PER_DEG_LON, float(n.get("lat")) * M_PER_DEG_LAT)
             for n in root.iter("node")}
    ways = {w.get("id"): np.array([nodes[nd.get("ref")] for nd in w.iter("nd")]) for w in root.iter("way")}
    out = []
    for rel in root.iter("relation"):
        tags = {t.get("k"): t.get("v") for t in rel.iter("tag")}
        if tags.get("subtype") != "crosswalk":
            continue
        members = {m.get("role"): ways[m.get("ref")] for m in rel.iter("member")}
        left, right = members["left"], members["right"]
        # Axis: mean direction of the two bounds. The strip runs where the two
        # bounds overlap along it (one bound often runs on past the curb).
        dl, dr = left[-1] - left[0], right[-1] - right[0]
        if dl @ dr < 0:
            dr = -dr
        u = dl / np.linalg.norm(dl) + dr / np.linalg.norm(dr)
        u = u / np.linalg.norm(u)
        c = np.vstack([left, right]).mean(axis=0)
        n = np.array([-u[1], u[0]])
        sl, sr = (left - c) @ u, (right - c) @ u
        lo, hi = max(sl.min(), sr.min()), min(sl.max(), sr.max())
        mid_lat = (np.mean((left - c) @ n) + np.mean((right - c) @ n)) / 2
        width = abs(np.mean((left - c) @ n) - np.mean((right - c) @ n))
        a, b = c + lo * u + mid_lat * n, c + hi * u + mid_lat * n
        if (a[0], a[1]) > (b[0], b[1]) and abs(u[0]) > abs(u[1]) or abs(u[1]) >= abs(u[0]) and a[1] > b[1]:
            a, b = b, a  # a is the west end (E-W strips) or the south end (N-S strips)
        name = tags.get("name", rel.get("id")).replace("_crosswalk", "")
        out.append({"name": name, "a": [round(float(v), 2) for v in a],
                    "b": [round(float(v), 2) for v in b], "width_m": round(float(width), 2),
                    "length_m": round(float(np.hypot(*(b - a))), 2)})
    return sorted(out, key=lambda c: c["name"])


def load_site(path: Path = SITE) -> tuple[dict, list[Crosswalk]]:
    site = yaml.safe_load(path.read_text())
    rules = ZoneRules(**site.get("zones", {}))
    cws = [Crosswalk(name=c["name"], a=tuple(c["a"]), b=tuple(c["b"]), width_m=c["width_m"],
                     walk_light=c["walk_light"], veh_light=c["veh_light"], rules=rules)
           for c in site["crosswalks"]]
    return site, cws


# ---------- signal ----------

class LightTimeline:
    """State of each light at any time, from the change table."""

    def __init__(self, lights: pd.DataFrame):
        self.t = lights["t_s"].to_numpy(float)
        self.states = {c: lights[c].to_numpy(int) for c in lights.columns if c != "t_s"}

    def state(self, light: int, t) -> np.ndarray:
        i = np.searchsorted(self.t, np.asarray(t, float), side="right") - 1
        return self.states[light][np.clip(i, 0, None)]

    def onsets(self, light: int, frm: int, to: int) -> np.ndarray:
        s = self.states[light]
        return self.t[1:][(s[:-1] == frm) & (s[1:] == to)]

    def next_change(self, t: float, lights: tuple[int, ...]) -> float:
        i = np.searchsorted(self.t, t, side="right")
        cur = tuple(self.states[l][max(i - 1, 0)] for l in lights)
        for k in range(i, len(self.t)):
            if tuple(self.states[l][k] for l in lights) != cur:
                return float(self.t[k])
        return float("inf")

    def phase(self, t: float, walk_light: int, veh_light: int) -> tuple[str, float]:
        """Recorded phase in the contract's terms and seconds until it changes.

        Parallel light green -> WALK, yellow -> CLEARANCE; crossing-traffic light
        green -> VEH_GREEN, yellow -> VEH_YELLOW; both red -> ALL_RED before a
        walk and BUFFER before vehicle green.
        """
        w, v = int(self.state(walk_light, t)), int(self.state(veh_light, t))
        nxt = self.next_change(t, (walk_light, veh_light))
        left = max(0.0, nxt - t) if np.isfinite(nxt) else 0.0
        if w == GREEN:
            return "WALK", left
        if w == YELLOW:
            return "CLEARANCE", left
        if v == GREEN:
            return "VEH_GREEN", left
        if v == YELLOW:
            return "VEH_YELLOW", left
        nxt_walk = int(self.state(walk_light, nxt)) if np.isfinite(nxt) else RED
        return ("ALL_RED" if nxt_walk == GREEN else "BUFFER"), left


# ---------- crossings and observations ----------

def crossings_table(peds: pd.DataFrame, cws: list[Crosswalk], lights: LightTimeline) -> pd.DataFrame:
    rows = []
    for pid, tr in peds.groupby("id", sort=True):
        for cw in cws:
            for c in extract_crossings(tr, cw):
                c["ped_id"] = int(pid)
                c["mean_vel_mps"] = float(tr[(tr.t >= c["t_enter_s"]) & (tr.t <= c["t_exit_s"])]["speed_raw"].mean())
                state = int(lights.state(cw.walk_light, c["t_enter_s"]))
                c["light_at_entry"] = {GREEN: "green", YELLOW: "yellow", RED: "red"}[state]
                reds = lights.onsets(cw.walk_light, YELLOW, RED)
                c["stranded"] = bool(np.any((reds > c["t_enter_s"]) & (reds < c["t_exit_s"])))
                c["late_entry"] = state == YELLOW
                c["red_entry"] = state == RED
                rows.append(c)
    cols = ["ped_id", "crosswalk", "direction", "t_enter_s", "t_exit_s", "duration_s", "s_enter_m",
            "s_exit_m", "distance_m", "length_m", "speed_mps", "path_m", "path_speed_mps", "mean_vel_mps",
            "light_at_entry", "stranded", "late_entry", "red_entry"]
    return pd.DataFrame(rows, columns=cols).sort_values(["t_enter_s", "ped_id"]).reset_index(drop=True)


def _vehicle_rows(veh: pd.DataFrame, cw: Crosswalk, out_sign: float) -> pd.DataFrame:
    """Vehicles on the road this crosswalk crosses, in viewer terms (lane, pos_m to stop line)."""
    s, lat = cw.project(veh["x"].to_numpy(), veh["y"].to_numpy())
    hw = cw.width_m / 2
    keep = (s >= -1) & (s <= cw.length_m + 1) & (np.abs(lat) <= hw + 40)
    v = veh.loc[keep, ["t", "frame_id", "id", "speed_mps"]].copy()
    lat_k = lat[keep]
    outside = np.sign(lat_k) == out_sign
    # stop line taken 1 m before the strip; outside the intersection is "before" it
    v["pos_m"] = np.where(outside, -(np.abs(lat_k) - hw - 1.0), np.abs(lat_k) + hw + 1.0)
    v["lane"] = (s[keep] > cw.length_m / 2).astype(int)
    v["queued"] = outside & (v["speed_mps"] < 1.0) & (np.abs(lat_k) - hw <= 40)
    return v


def observation_stream(peds: pd.DataFrame, veh: pd.DataFrame, cw: Crosswalk, lights: LightTimeline,
                       centre: np.ndarray, frame_dt: float) -> dict:
    """Per-frame observations for one crosswalk plus the recorded phase."""
    mid = (np.array(cw.a) + np.array(cw.b)) / 2
    out_sign = float(np.sign(np.dot(mid - centre, cw.normal))) or 1.0
    states = []
    for pid, tr in peds.groupby("id", sort=True):
        st = ped_states(tr, cw)
        if not st.empty:
            st["id"] = int(pid)
            states.append(st)
    ps = pd.concat(states, ignore_index=True) if states else pd.DataFrame(
        columns=["t", "zone", "pos_m", "lat_m", "wait_s", "speed_mps", "id"])
    vs = _vehicle_rows(veh, cw, out_sign)
    frames = np.round(np.arange(0, peds["t"].max() + frame_dt / 2, frame_dt) / frame_dt).astype(int)
    ps["frame"] = np.round(ps["t"] / frame_dt).astype(int)
    vs["frame"] = vs["frame_id"].astype(int)
    ped_by_f = {f: g for f, g in ps.groupby("frame")}
    veh_by_f = {f: g for f, g in vs.groupby("frame")}
    ticks = []
    for f in frames:
        t = round(float(f * frame_dt), 3)
        phase, left = lights.phase(t, cw.walk_light, cw.veh_light)
        pg, vg = ped_by_f.get(f), veh_by_f.get(f)
        ticks.append({
            "t": t, "recorded_phase": phase, "recorded_time_left_s": round(left, 2),
            "veh_queue": int(vg["queued"].sum()) if vg is not None else 0,
            "peds": [] if pg is None else [
                {"id": int(r.id), "zone": r.zone, "pos_m": round(float(r.pos_m), 2),
                 "lat_m": round(float(r.lat_m), 2), "speed_mps": round(float(r.speed_mps), 3),
                 "wait_s": round(float(r.wait_s), 1), "kind": "unknown"} for r in pg.itertuples()],
            "vehicles": [] if vg is None else [
                {"id": int(r.id), "lane": int(r.lane), "pos_m": round(float(r.pos_m), 2),
                 "speed_mps": round(float(r.speed_mps), 2)} for r in vg.itertuples()],
        })
    return {
        "meta": {"dataset": "SinD", "crosswalk": cw.name, "crossing_length_m": round(cw.length_m, 2),
                 "width_m": cw.width_m, "walk_light": cw.walk_light, "veh_light": cw.veh_light,
                 "dt": frame_dt, "detection_health": 1.0, "zone_rules": asdict(cw.rules)},
        "ticks": ticks,
    }


def observations_summary(cx: pd.DataFrame, streams: dict[str, dict], duration_s: float,
                         recording: str, city: str) -> pd.DataFrame:
    """Speeds, stranded, late entries and empty-phase seconds per crosswalk and overall."""
    rows = []
    for name in [*sorted(streams), "all"]:
        sub = cx if name == "all" else cx[cx.crosswalk == name]
        sp = sub["speed_mps"]
        if name == "all":
            empty = sum(_empty_walk_s(s) for s in streams.values())
            walk = sum(_walk_s(s) for s in streams.values())
        else:
            empty, walk = _empty_walk_s(streams[name]), _walk_s(streams[name])
        rows.append({
            "dataset": "SinD", "city": city, "country": "CN", "recording": recording, "crosswalk": name,
            "duration_s": round(duration_s, 1), "crossings": len(sub),
            "speed_mean_mps": sp.mean(), "speed_median_mps": sp.median(), "speed_p15_mps": sp.quantile(0.15),
            "speed_min_mps": sp.min(),
            "share_below_1_0": (sp < 1.0).mean(), "share_below_1_07": (sp < 1.07).mean(),
            "share_below_0_7": (sp < 0.7).mean(),
            "stranded": int(sub["stranded"].sum()), "stranded_rate": sub["stranded"].mean(),
            "late_entries": int(sub["late_entry"].sum()), "red_entries": int(sub["red_entry"].sum()),
            "walk_s": round(walk, 1), "empty_walk_s": round(empty, 1),
            "empty_walk_s_per_h": round(empty * 3600 / duration_s, 1),
        })
    return pd.DataFrame(rows)


def _walk_s(stream: dict) -> float:
    return stream["meta"]["dt"] * sum(t["recorded_phase"] == "WALK" for t in stream["ticks"])


def _empty_walk_s(stream: dict) -> float:
    busy = {"waiting_near", "waiting_far", "crosswalk"}
    return stream["meta"]["dt"] * sum(
        t["recorded_phase"] == "WALK" and not any(p["zone"] in busy for p in t["peds"]) for t in stream["ticks"])


def speed_chart(cx: pd.DataFrame, out: Path, label: str) -> Path:
    """Histogram of crossing speeds with the three design speeds marked."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 4))
    bins = np.arange(0.3, max(2.4, cx["speed_mps"].max() + 0.1), 0.1)
    ax.hist(cx["speed_mps"], bins=bins, color="#257de0", edgecolor="white", linewidth=2, zorder=3)
    for v, name in [(0.7, "KR protected 0.7"), (1.0, "KR 1.0"), (1.07, "US 1.07")]:
        ax.axvline(v, color="#191919", lw=1, ls="--", zorder=4)
        ax.text(v, ax.get_ylim()[1] * 0.97, f" {name}", rotation=90, va="top", ha="right", fontsize=8, color="#191919")
    ax.set_xlabel("Crossing speed (m/s): distance along the crosswalk / time inside it")
    ax.set_ylabel("Crossings")
    ax.grid(axis="y", color="#e6e6e6")
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.suptitle(f"Pedestrian crossing speeds, {label} (n = {len(cx)})", x=0.01, ha="left", fontweight="bold")
    fig.text(0.01, 0.005, "Source: SinD (Xu et al., ITSC 2022), public sample recording; replayed public data",
             fontsize=8, color="#666666")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(out, dpi=150, facecolor="white")
    plt.close(fig)
    return out


def load(recording: str, site_path: Path = SITE, raw: Path = RAW, tracks: Path = TRACKS,
         results: Path = RESULTS) -> dict:
    site, cws = load_site(site_path)
    rec = recording_dir(recording, raw)
    meta = recording_meta(rec)
    lights = LightTimeline(load_lights(rec))
    peds = load_peds(rec, site.get("filters", {}).get("static_max_displacement_m"))
    veh = load_vehicles(rec)
    if peds.attrs["static_ids"]:
        print(f"dropped static pedestrian tracks: {', '.join(f'P{i}' for i in peds.attrs['static_ids'])}")
    frame_dt = float(np.median(np.diff(np.sort(peds["t"].unique()))))
    centre = np.mean([(np.array(c.a) + np.array(c.b)) / 2 for c in cws], axis=0)
    tracks.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)
    cx = crossings_table(peds, cws, lights)
    cx_path = tracks / f"sind_{recording}_crossings.csv"
    cx.to_csv(cx_path, index=False, float_format="%.4f")
    streams, written = {}, [cx_path]
    for cw in cws:
        st = observation_stream(peds, veh, cw, lights, centre, frame_dt)
        st["meta"].update({"recording": recording, "city": meta.get("City"), "source_files": str(rec.relative_to(ROOT))})
        streams[cw.name] = st
        p = tracks / f"sind_{recording}_{cw.name}.json"
        p.write_text(json.dumps(st, separators=(",", ":")))
        written.append(p)
    duration = float(peds["t"].max())
    summary = observations_summary(cx, streams, duration, recording, str(meta.get("City")))
    sp = results / "observations_sind.csv"
    summary.to_csv(sp, index=False, float_format="%.4f")
    written.append(sp)
    if len(cx):
        written.append(speed_chart(cx, results / f"speeds_sind_{recording}.png",
                                   f"SinD {meta.get('City')} {recording}"))
    return {"crossings": cx, "summary": summary, "written": written}


def check(recording: str, n: int, site_path: Path = SITE, raw: Path = RAW, tracks: Path = TRACKS) -> None:
    """Print the raw first and last in-crosswalk rows for ``n`` crossings, for a hand check."""
    _, cws = load_site(site_path)
    by_name = {c.name: c for c in cws}
    cx = pd.read_csv(tracks / f"sind_{recording}_crossings.csv")
    rec = recording_dir(recording, raw)
    ped = pd.read_csv(rec / "Ped_smoothed_tracks.csv")
    pick = cx.sample(n=min(n, len(cx)), random_state=0).sort_values("t_enter_s")
    for r in pick.itertuples():
        cw = by_name[r.crosswalk]
        tr = ped[ped.track_id == f"P{r.ped_id}"]
        t = tr.timestamp_ms / 1000
        first = tr[np.isclose(t, r.t_enter_s, atol=1e-3)].iloc[0]
        last = tr[np.isclose(t, r.t_exit_s, atol=1e-3)].iloc[0]
        print(f"P{r.ped_id} {r.crosswalk} {r.direction}: raw rows frame {first.frame_id} "
              f"(t={first.timestamp_ms:.1f} ms, x={first.x:.3f}, y={first.y:.3f}) -> frame {last.frame_id} "
              f"(t={last.timestamp_ms:.1f} ms, x={last.x:.3f}, y={last.y:.3f}); axis u={cw.axis.round(4).tolist()}; "
              f"table speed {r.speed_mps:.3f} m/s")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SinD loader")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("download")
    g = sub.add_parser("geometry")
    g.add_argument("--map", type=Path, default=RAW / "Tianjin" / "map_relink_law_save.osm")
    ld = sub.add_parser("load")
    ld.add_argument("--recording", default="8_2_1")
    ld.add_argument("--site", type=Path, default=SITE)
    ck = sub.add_parser("check")
    ck.add_argument("--recording", default="8_2_1")
    ck.add_argument("--n", type=int, default=10)
    args = ap.parse_args(argv)
    if args.cmd == "download":
        download()
    elif args.cmd == "geometry":
        print(yaml.safe_dump({"crosswalks": crosswalks_from_osm(args.map)}, sort_keys=False))
    elif args.cmd == "load":
        res = load(args.recording, args.site)
        for p in res["written"]:
            print(f"wrote {p.relative_to(ROOT)}")
        pd.set_option("display.width", 200)
        print(res["summary"].T.to_string())
    elif args.cmd == "check":
        check(args.recording, args.n)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
