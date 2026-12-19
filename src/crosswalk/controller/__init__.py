"""Signal controllers. get_controller(name) returns a fresh instance; call reset() before step()."""

from crosswalk.controller.actuated import Actuated
from crosswalk.controller.adaptive import AdaptiveA, AdaptiveB
from crosswalk.controller.base import RuleController, ped_time_s
from crosswalk.controller.extend_only import ExtendOnly
from crosswalk.controller.fixed import Fixed

_CLASSES = {c.name: c for c in (Fixed, Actuated, ExtendOnly, AdaptiveA, AdaptiveB)}
CONTROLLERS = list(_CLASSES)


def get_controller(name: str) -> RuleController:
    try:
        return _CLASSES[name]()
    except KeyError:
        raise KeyError(f"unknown controller {name!r}; choose from {CONTROLLERS}") from None


__all__ = ["CONTROLLERS", "get_controller", "ped_time_s", "RuleController"]
