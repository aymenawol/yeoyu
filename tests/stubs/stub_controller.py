"""Fixed-timing stand-in for the real controllers (Workstream A).

Implements the Controller protocol from crosswalk.types so shadow mode can be
built and tested before feat/engine merges. It ignores the observations and
cycles VEH_GREEN -> VEH_YELLOW -> ALL_RED -> WALK -> CLEARANCE -> BUFFER.

Yellow, all-red and buffer times are not in config/profiles.yaml yet (open
question for Aymen in DECISIONS.md). The stub uses the fixture's values
(3 s, 1 s, 1 s), which exist only for testing.
"""

from crosswalk.types import Observation, Phase, SignalCommand

YELLOW_S, ALL_RED_S, BUFFER_S = 3.0, 1.0, 1.0
ORDER = [Phase.VEH_GREEN, Phase.VEH_YELLOW, Phase.ALL_RED, Phase.WALK, Phase.CLEARANCE, Phase.BUFFER]


class StubController:
    name = "stub_fixed"

    def reset(self, profile: dict, crossing_length_m: float) -> None:
        self.durations = {
            Phase.VEH_GREEN: float(profile["veh_min_green_s"]),
            Phase.VEH_YELLOW: YELLOW_S,
            Phase.ALL_RED: ALL_RED_S,
            Phase.WALK: float(profile["walk_min_s"]),
            Phase.CLEARANCE: crossing_length_m / float(profile["design_speed_mps"]),
            Phase.BUFFER: BUFFER_S,
        }
        self.phase = Phase.VEH_GREEN
        self.left = self.durations[self.phase]
        self.started = False

    def step(self, obs: Observation, dt: float) -> SignalCommand:
        reason = ""
        if not self.started:
            self.started = True
        else:
            self.left -= dt
            if self.left <= 1e-9:
                self.phase = ORDER[(ORDER.index(self.phase) + 1) % len(ORDER)]
                self.left += self.durations[self.phase]
                reason = f"fixed timing: {self.phase.value}"
        return SignalCommand(phase=self.phase, time_left_s=max(self.left, 0.0),
                             extension_used_s=0.0, reason=reason)


def get_controller(name: str) -> StubController:
    if name not in ("stub", "stub_fixed"):
        raise KeyError(f"stub only provides 'stub_fixed', not {name!r}")
    return StubController()
