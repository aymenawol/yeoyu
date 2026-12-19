"""Drop-ins rewind to the moment on screen: re-run ticks match the first run, and the person is there at once."""

import json

from crosswalk.sim.live import LiveSession


def test_rewind_replays_the_same_ticks_and_adds_at_once():
    a = LiveSession("commute_peak", ["fixed", "adaptive_A"], "US", seed=3)
    b = LiveSession("commute_peak", ["fixed", "adaptive_A"], "US", seed=3)
    ticks = a.step_until(30.0)
    b.step_until(30.0)
    assert a.rewind(27.45)
    assert abs(a.t - 27.5) < 1e-9
    again = a.step_until(30.0)
    assert json.dumps(again) == json.dumps(ticks[-len(again):])   # same as never rewinding

    ids = b.inject("slow_walker", 0, at=27.45)
    assert abs(b.t - 27.5) < 1e-9
    first = b.step_until(27.6)[0]
    for sim in first:
        assert {p["id"] for p in sim["peds"]} >= set(ids)


def test_two_drop_ins_both_stay():
    s = LiveSession("commute_peak", ["adaptive_A"], "US", seed=1)
    s.step_until(20.0)
    one = s.inject("child", 0, at=18.0)
    s.step_until(22.0)
    two = s.inject("wheelchair", 1, at=19.0)   # earlier than the last drop-in: no rewind past it
    tick = s.step_until(s.t + 0.2)[0][0]
    assert set(one + two) <= {p["id"] for p in tick["peds"]}
