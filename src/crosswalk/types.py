"""Shared data types and the Controller protocol.

Part of the shared contract (docs/contract.md): frozen until the merge of
feat/engine and feat/demo-data. Change only by a pull request both owners
have seen.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Protocol


class Phase(str, Enum):
    VEH_GREEN = "VEH_GREEN"
    VEH_YELLOW = "VEH_YELLOW"
    ALL_RED = "ALL_RED"
    WALK = "WALK"
    CLEARANCE = "CLEARANCE"
    BUFFER = "BUFFER"


@dataclass(frozen=True)
class PedState:
    id: int
    zone: str          # waiting_near | waiting_far | approach | crosswalk | done
    pos_m: float       # distance travelled along the crosswalk, 0..length
    lat_m: float       # sideways offset, for drawing only
    speed_mps: float   # smoothed
    wait_s: float
    kind: str          # adult | older | mobility_aid | child | group | distracted | unknown


@dataclass(frozen=True)
class Observation:
    t: float
    peds: tuple[PedState, ...]
    veh_queue: int
    detection_health: float   # 0..1
    emergency: bool


@dataclass(frozen=True)
class SignalCommand:
    phase: Phase
    time_left_s: float
    extension_used_s: float
    reason: str               # empty unless something changed this tick


class Controller(Protocol):
    name: str

    def reset(self, profile: dict, crossing_length_m: float) -> None: ...

    def step(self, obs: Observation, dt: float) -> SignalCommand: ...
