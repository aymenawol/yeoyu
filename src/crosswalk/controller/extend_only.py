"""Extend-only: camera call plus predictive extension up to ext_max_s (deployed Korean systems)."""

from crosswalk.controller.base import RuleController


class ExtendOnly(RuleController):
    name = "extend_only"
    call = "camera"
    extend = True
