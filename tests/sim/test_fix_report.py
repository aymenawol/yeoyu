"""Task 6: fix report ranking and recommendations."""

import pandas as pd

from crosswalk.fix_report import build, slow_share
from crosswalk.sim import load_scenarios, scenario


def rows(name, cycles, cap, stranded, peds=100):
    return [{"scenario": name, "controller": "adaptive_A", "profile": "KR", "seed": s, "peds": peds,
             "stranded": stranded, "cycles": cycles, "cycles_cap_hit": cap} for s in (1, 2)]


def test_ranks_and_recommends():
    df = pd.DataFrame(rows("quiet_night", 50, 0, 0) + rows("senior_zone_12m", 50, 5, 1)
                      + rows("senior_zone_30m", 50, 25, 4) + rows("strip_tourists", 50, 20, 3)
                      + rows("senior_zone_30m@ext_max_s=3", 50, 40, 9))
    rep = build(df, "adaptive_A", "KR", load_scenarios())
    assert list(rep["scenario"]) == ["senior_zone_30m", "strip_tourists", "senior_zone_12m", "quiet_night"]
    top = rep.iloc[0]
    assert top["flagged"] and "refuge island" in top["suggested_change"]
    assert "protection-zone" in top["suggested_change"]
    assert rep.set_index("scenario").loc["strip_tourists", "suggested_change"] == "site review"
    assert not rep.set_index("scenario").loc["quiet_night", "flagged"]


def test_slow_share_of_senior_zone():
    assert abs(slow_share(scenario("senior_zone_30m")) - 0.40) < 1e-9
    assert slow_share(scenario("strip_tourists")) == 0.0
