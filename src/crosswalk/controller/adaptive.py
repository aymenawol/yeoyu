"""This project: rules 1-5 and 7, plus the event profile (rule 6).

adaptive_A ends WALK early only (deployable). adaptive_B also ends the
remaining clearance when the crossing is empty (needs a rule change).
"""

from crosswalk.controller.base import RuleController


class AdaptiveA(RuleController):
    name = "adaptive_A"
    call = "camera"
    group_hold = True
    extend = True
    early = "walk"
    event_profile = True


class AdaptiveB(AdaptiveA):
    name = "adaptive_B"
    early = "clearance"
