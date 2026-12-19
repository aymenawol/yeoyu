"""Crosswalk simulator: scenarios, pedestrians, vehicles, sensing and the run loop."""

from __future__ import annotations

import copy
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT / "config"


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def load_scenarios(path: Path = CONFIG / "scenarios.yaml") -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def scenario(name: str, cfg: dict | None = None) -> dict:
    cfg = cfg or load_scenarios()
    if name not in cfg["scenarios"]:
        raise KeyError(f"unknown scenario {name!r}")
    sc = _merge(cfg["defaults"], cfg["scenarios"][name])
    sc["name"] = name
    return sc


def load_profiles(path: Path = CONFIG / "profiles.yaml") -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def profile_for(name: str, sc: dict, overrides: dict | None = None) -> dict:
    """Timing profile plus any sweep override and the scenario's event windows."""
    prof = dict(load_profiles()[name])
    prof.update(overrides or {})
    if sc.get("event"):
        events = yaml.safe_load((CONFIG / "events.yaml").read_text(encoding="utf-8"))
        prof["event_windows"] = events[sc["event"]]
    return prof
