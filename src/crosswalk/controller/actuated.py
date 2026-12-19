"""Actuated: push-button call, standard length, served once vehicle minimum green is met."""

from crosswalk.controller.base import RuleController


class Actuated(RuleController):
    name = "actuated"
    call = "button"
    uses_camera = False
