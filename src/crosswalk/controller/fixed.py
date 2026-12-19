"""Fixed time: a pedestrian phase of standard length every cycle (most signals today)."""

from crosswalk.controller.base import RuleController


class Fixed(RuleController):
    name = "fixed"
    call = "every_cycle"
    uses_camera = False
