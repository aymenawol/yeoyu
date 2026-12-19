import csv
from pathlib import Path

import pandas as pd
import pytest

from crosswalk import report

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "fixtures" / "sample_results.csv"
BASE_CHARTS = {"headline.png", "profiles.png", "summary.csv"} | {
    f"scenario_{m}.png" for m in report.METRICS
}


def test_fixture_writes_every_chart(tmp_path):
    written = report.build_report(FIXTURE, tmp_path)
    names = {p.name for p in written}
    assert names == BASE_CHARTS
    for p in written:
        assert p.stat().st_size > 1000


def test_summary_numbers_come_from_csv(tmp_path):
    report.build_report(FIXTURE, tmp_path)
    s = pd.read_csv(tmp_path / "summary.csv")
    raw = pd.read_csv(FIXTURE)
    r = s[(s.scenario == "fixture_senior_zone") & (s.controller == "adaptive_A")].iloc[0]
    want = raw[(raw.scenario == "fixture_senior_zone") & (raw.controller == "adaptive_A")]
    assert r.n == 2
    assert r.veh_delay_mean_s_mean == pytest.approx(want.veh_delay_mean_s.mean())
    # two seeds: t(1) = 12.706, sd of (13.8, 13.5) = 0.2121
    assert r.veh_delay_mean_s_ci95 == pytest.approx(12.706 * 0.212132 / 2 ** 0.5, rel=1e-4)


def test_sweep_rows_make_sensitivity_charts(tmp_path):
    rows = list(csv.reader(FIXTURE.open()))
    header, body = rows[0], rows[1:]
    out = [header]
    for value in (3, 6, 9):
        for r in body:
            r = list(r)
            r[0] = f"{r[0]}@ext_max_s={value}"
            out.append(r)
    path = tmp_path / "sweep.csv"
    with path.open("w", newline="") as f:
        csv.writer(f).writerows(out)
    written = {p.name for p in report.build_report(path, tmp_path / "out")}
    assert written == {"sensitivity_ext_max_s.png"}


def test_wrong_columns_rejected(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("scenario,controller\nx,fixed\n")
    with pytest.raises(report.ResultsError, match="Missing"):
        report.build_report(bad, tmp_path)


def test_cli(tmp_path, capsys):
    assert report.main(["--results", str(FIXTURE), "--out", str(tmp_path)]) == 0
    assert "headline.png" in capsys.readouterr().out
