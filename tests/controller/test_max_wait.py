"""The wait cap holds to the tick: WALK shows by ped_max_wait_s even though waits start between ticks.

Heavy traffic (no gap-out), lone adults (no group), and max green and the group hold set out of
reach, so the cap is the only thing that serves anyone. Before the fix the walk came up to one
tick (0.1 s) late, e.g. 60.1 s against a 60 s cap.
"""

import pytest

from crosswalk.controller import get_controller
from crosswalk.sim import profile_for, scenario
from crosswalk.sim.runner import run

CAP = 60.0


@pytest.mark.parametrize("name", ["actuated", "extend_only", "adaptive_A", "adaptive_B"])
def test_wait_cap_is_exact(name):
    sc = scenario("commute_peak")
    sc.update(duration_s=1500, length_m=12.0)
    sc["peds"] = [{"rate_per_h": 40, "mix": {"adult": 1.0}}]
    sc["vehicles"]["rate_per_h"] = 1600
    sc["sensing"] = {"miss_prob": 0.0, "pos_sd_m": 0.0, "speed_sd_mps": 0.0}
    prof = profile_for("US", sc, {"ped_max_wait_s": CAP, "veh_max_green_s": 300, "hold_max_s": 300, "group_size": 50})
    worst = max(run(sc, get_controller(name), prof, seed).metrics["ped_wait_max_s"] for seed in range(4))
    assert CAP - 1.0 < worst <= CAP   # the cap is what serves people here, and never late
