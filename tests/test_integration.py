"""End-to-end test for the merged prototype (docs/contract.md, After both branches merge).

Skipped until feat/engine and feat/demo-data are both merged into main.
feat/demo-data removes the skip mark as its last merge step.
"""

import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONTROLLERS = ["fixed", "actuated", "extend_only", "adaptive_A", "adaptive_B"]
RESULT_COLUMNS = [
    "scenario", "controller", "profile", "seed", "peds", "stranded", "stranded_rate",
    "ped_wait_mean_s", "ped_wait_p95_s", "ped_wait_max_s", "veh_delay_mean_s",
    "veh_queue_max", "returned_green_s", "cycles", "cycles_extended", "cycles_cap_hit",
    "ext_mean_s",
]


def _run(*args: str) -> None:
    subprocess.run([sys.executable, "-m", *args], cwd=ROOT, check=True)


@pytest.mark.skip(reason="runs after feat/engine and feat/demo-data both merge")
def test_end_to_end(tmp_path):
    import jsonschema

    from crosswalk.controller import get_controller

    for name in CONTROLLERS:
        assert get_controller(name).name == name

    _run("crosswalk.experiments", "--quick")

    results = ROOT / "results" / "results.csv"
    with results.open(newline="") as f:
        reader = csv.reader(f)
        assert next(reader) == RESULT_COLUMNS
        rows = list(reader)
    assert {row[1] for row in rows} == set(CONTROLLERS)

    schema = json.loads((ROOT / "schemas" / "event_log.schema.json").read_text())
    logs = sorted((ROOT / "results" / "logs").glob("*.json"))
    assert logs
    for log in logs:
        jsonschema.validate(json.loads(log.read_text()), schema)

    _run("crosswalk.report", "--results", str(results))
