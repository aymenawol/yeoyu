"""Checks on viewer/index.html that run without a browser.

The viewer carries its own copy of the event-log schema so it works offline
from file://. These tests keep that copy equal to schemas/event_log.schema.json
and run the viewer's validator (in Node, when available) against the fixture
and against broken logs.
"""

import copy
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HTML = (ROOT / "viewer" / "index.html").read_text(encoding="utf-8")
SCHEMA = json.loads((ROOT / "schemas" / "event_log.schema.json").read_text())
SAMPLE = json.loads((ROOT / "fixtures" / "sample_log.json").read_text())


def _block(script_id: str) -> str:
    m = re.search(rf'<script[^>]*id="{script_id}"[^>]*>(.*?)</script>', HTML, re.S)
    assert m, f"script block {script_id} missing from viewer/index.html"
    return m.group(1)


def test_embedded_schema_matches_contract():
    assert json.loads(_block("schema")) == SCHEMA


def test_viewer_needs_no_network():
    assert not re.search(r'(src|href)="https?://', HTML)
    assert "fetch(" not in HTML


def _broken_logs() -> dict[str, dict]:
    cases = {}
    bad = copy.deepcopy(SAMPLE); del bad["meta"]["profile"]; cases["missing profile"] = bad
    bad = copy.deepcopy(SAMPLE); bad["ticks"][5]["phase"] = "GREEN"; cases["bad phase"] = bad
    bad = copy.deepcopy(SAMPLE); bad["ticks"][3]["peds"][0]["speed"] = 1.0; cases["extra field"] = bad
    bad = copy.deepcopy(SAMPLE); bad["meta"]["schema_version"] = 2; cases["wrong version"] = bad
    bad = copy.deepcopy(SAMPLE); bad["ticks"][0]["veh_queue"] = 1.5; cases["float queue"] = bad
    return cases


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_validator_accepts_fixture_and_rejects_broken(tmp_path):
    js = tmp_path / "validator.js"
    js.write_text(_block("validator"), encoding="utf-8")
    cases = {"sample": SAMPLE, **_broken_logs()}
    data = tmp_path / "cases.json"
    data.write_text(json.dumps({"schema": SCHEMA, "cases": cases}))
    runner = tmp_path / "run.js"
    runner.write_text(
        "const {validateSchema} = require(process.argv[2]);\n"
        "const d = JSON.parse(require('fs').readFileSync(process.argv[3], 'utf8'));\n"
        "const out = {};\n"
        "for (const [k, v] of Object.entries(d.cases)) out[k] = validateSchema(d.schema, v, 5);\n"
        "console.log(JSON.stringify(out));\n"
    )
    res = subprocess.run(["node", str(runner), str(js), str(data)],
                         capture_output=True, text=True, check=True)
    out = json.loads(res.stdout)
    assert out["sample"] == []
    for name in _broken_logs():
        assert out[name], f"viewer validator accepted a broken log: {name}"
    assert any('"profile"' in e for e in out["missing profile"])
    assert any("GREEN" in e for e in out["bad phase"])
    assert any('"speed"' in e for e in out["extra field"])


def test_python_schema_agrees_on_broken_logs():
    jsonschema = pytest.importorskip("jsonschema")
    jsonschema.validate(SAMPLE, SCHEMA)
    for name, bad in _broken_logs().items():
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(bad, SCHEMA)
