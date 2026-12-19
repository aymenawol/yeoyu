"""The web build: the shared protocol, and a bundle that runs on its own."""

import json
import subprocess
import sys
import zipfile

from crosswalk.sim.protocol import Endpoint, scenarios_payload
from crosswalk.web import build


def test_protocol_round_trip():
    ep = Endpoint()
    assert ep.handle({"op": "need", "until": 1}) == []          # nothing before start
    meta = ep.handle({"op": "start", "scenario": "quiet_night", "controllers": ["fixed", "adaptive_A"]})
    assert meta[0]["type"] == "meta" and len(meta[0]["sims"]) == 2
    ticks = json.loads(ep.handle_json(json.dumps({"op": "need", "until": 2.0})))
    assert ticks[0]["type"] == "ticks" and len(ticks[0]["data"]) == 20 and len(ticks[0]["data"][0]) == 2
    assert ep.handle({"op": "inject", "kind": "child", "side": 1})[0]["type"] == "injected"
    assert ep.handle({"op": "inject", "kind": "dragon"})[0]["type"] == "error"
    assert scenarios_payload("browser")["engine"] == "browser"


def test_web_build(tmp_path):
    out = build(tmp_path / "web")
    assert 'class="web"' in (out / "index.html").read_text(encoding="utf-8")
    assert json.loads((out / "api" / "scenarios.json").read_text(encoding="utf-8"))["engine"] == "browser"
    logs = json.loads((out / "api" / "logs.json").read_text(encoding="utf-8"))["logs"]
    assert not any("shadow" in f for f in logs)      # SinD-derived logs are never published
    names = zipfile.ZipFile(out / "py" / "app.zip").namelist()
    assert "src/crosswalk/sim/protocol.py" in names and "config/scenarios.yaml" in names


def test_bundle_runs_alone(tmp_path):
    """The zipped code imports and simulates without the repo, as it does in Pyodide."""
    out = build(tmp_path / "web")
    app = tmp_path / "app"
    zipfile.ZipFile(out / "py" / "app.zip").extractall(app)
    code = (
        "import sys; sys.path.insert(0, sys.argv[1] + '/src')\n"
        "import crosswalk.sim.protocol as p\n"
        "assert p.__file__.startswith(sys.argv[1]), p.__file__\n"
        "ep = p.Endpoint(); ep.handle({'op': 'start', 'scenario': 'senior_zone_30m'})\n"
        "print(len(ep.handle({'op': 'need', 'until': 5})[0]['data']))\n"
    )
    r = subprocess.run([sys.executable, "-c", code, str(app)], capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "50"


def test_finish_totals():
    """Skip to end: the whole scenario for each controller, same people for both."""
    ep = Endpoint()
    ep.handle({"op": "start", "scenario": "senior_zone_30m", "controllers": ["fixed", "adaptive_A"]})
    (reply,) = ep.handle({"op": "finish"})
    assert reply["type"] == "finished"
    fixed, ours = reply["results"]
    assert (fixed["controller"], ours["controller"]) == ("fixed", "adaptive_A")
    assert fixed["peds"] == ours["peds"] > 0
    assert fixed["returned_green_s"] == 0 and ours["returned_green_s"] > 0
