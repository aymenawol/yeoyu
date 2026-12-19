"""The message protocol of the live 3D view, without any transport.

The local server (crosswalk.live) carries these messages over a WebSocket; the web
build runs this same module inside the browser (Pyodide, in a Web Worker). Either
way the browser sends JSON requests and gets back a list of JSON replies:

    {"op": "start", "scenario": "commute_peak", "controllers": ["fixed", "adaptive_A"], "profile": "KR", "seed": 1}
        -> {"type": "meta", "sims": [...]}
    {"op": "need", "until": 123.4}          -> {"type": "ticks", "data": [[tickA, tickB], ...]}
    {"op": "inject", "kind": "slow_walker", "side": 0}
        -> {"type": "injected", "ids": [...], "t": ..., "kind": ...}
    {"op": "finish"}                         -> {"type": "finished", "results": [metrics per controller]}
    anything that fails                      -> {"type": "error", "message": "..."}
"""

from __future__ import annotations

import json

from crosswalk.controller import CONTROLLERS, get_controller
from crosswalk.sim import load_profiles, load_scenarios, profile_for, scenario
from crosswalk.sim.live import INJECT, LiveSession
from crosswalk.sim.runner import run


def scenarios_payload(engine: str) -> dict:
    """What the scenario and controller pickers offer. engine: "server" or "browser"."""
    cfg = load_scenarios()
    names = cfg["core"] + cfg["stretch"]
    return {"engine": engine,
            "scenarios": [{"name": n, "length_m": float(cfg["scenarios"][n].get("length_m", cfg["defaults"]["length_m"]))}
                          for n in names],
            "controllers": CONTROLLERS, "profiles": list(load_profiles()), "inject": list(INJECT)}


class Endpoint:
    """One viewer's session: handle() takes a request and returns the replies."""

    def __init__(self):
        self.session: LiveSession | None = None

    def handle(self, msg: dict) -> list[dict]:
        try:
            return self._handle(msg)
        except Exception as e:  # report and keep going
            return [{"type": "error", "message": f"{type(e).__name__}: {e}"}]

    def handle_json(self, text: str) -> str:
        return json.dumps(self.handle(json.loads(text)), separators=(",", ":"))

    def _handle(self, msg: dict) -> list[dict]:
        op = msg.get("op")
        if op == "start":
            ctrls = [c for c in msg.get("controllers", ["adaptive_A"]) if c in CONTROLLERS] or ["adaptive_A"]
            self.session = LiveSession(msg.get("scenario", "commute_peak"), ctrls, msg.get("profile", "KR"),
                                       int(msg.get("seed", 1)))
            return [{"type": "meta", "sims": [s.meta for s in self.session.sims]}]
        if self.session is None:
            return []
        if op == "need":
            ticks = self.session.step_until(float(msg["until"]))
            return [{"type": "ticks", "data": ticks}] if ticks else []
        if op == "inject":
            kind = msg.get("kind", "slow_walker")
            if kind not in INJECT:
                raise ValueError(f"unknown kind {kind!r}")
            at = msg.get("at")
            ids = self.session.inject(kind, 1 if int(msg.get("side", 0)) else 0,
                                      None if at is None else float(at))
            return [{"type": "injected", "ids": ids, "t": self.session.t, "kind": kind}]
        if op == "finish":
            return [{"type": "finished", "results": finish(self.session)}]
        return []


def finish(session: LiveSession) -> list[dict]:
    """The whole scenario, start to end, for each controller in the session: the totals the
    skip-to-end screen shows. Same seed, so the same people as the live view (drop-ins aside)."""
    out = []
    for s in session.sims:
        m = s.meta
        sc = scenario(m["scenario"])
        r = run(sc, get_controller(m["controller"]), profile_for(m["profile"], sc), int(m["seed"]))
        out.append({"controller": m["controller"], "duration_s": float(sc["duration_s"]), **r.metrics})
    return out
