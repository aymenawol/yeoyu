# Shared contract

Both branches (`feat/engine`, Aymen; `feat/demo-data`, Andre) build against the
files below. They are committed to `main` before anyone branches and frozen
until the merge. Each side tests against the fixtures, so neither needs the
other's code to make progress.

| File | Holds |
| --- | --- |
| `src/crosswalk/types.py` | Data types and the `Controller` protocol, below |
| `schemas/event_log.schema.json` | JSON Schema for the event log, below |
| `fixtures/sample_log.json` | A hand-made 60-second log with one extension and one early return |
| `fixtures/sample_results.csv` | Twenty made-up result rows covering two scenarios and all five controllers |
| `config/profiles.yaml` | `US`, `KR`, `KR_PROTECTED` timing values |
| `pyproject.toml` | Every dependency either branch needs |
| `tests/test_integration.py` | The end-to-end test, marked skip until the merge |

## Types

```python
class Phase(str, Enum):
    VEH_GREEN = "VEH_GREEN"; VEH_YELLOW = "VEH_YELLOW"; ALL_RED = "ALL_RED"
    WALK = "WALK"; CLEARANCE = "CLEARANCE"; BUFFER = "BUFFER"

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
```

Controllers are fetched by name after the merge:
`from crosswalk.controller import get_controller`, then
`get_controller("adaptive_A")`. Names: `fixed`, `actuated`, `extend_only`,
`adaptive_A`, `adaptive_B`.

## Event log

```json
{
  "meta": {"schema_version": 1, "source": "sim", "scenario": "senior_zone",
           "controller": "adaptive_A", "profile": "KR", "seed": 3,
           "crossing_length_m": 20.0, "dt": 0.1},
  "ticks": [
    {"t": 31.2, "phase": "WALK", "time_left_s": 4.1, "veh_queue": 3,
     "peds": [{"id": 4, "zone": "crosswalk", "pos_m": 12.4, "lat_m": 0.8,
               "speed_mps": 0.71, "kind": "older"}],
     "vehicles": [{"id": 7, "lane": 0, "pos_m": -6.0, "speed_mps": 0.0}]}
  ],
  "events": [
    {"t": 31.2, "kind": "extension", "value_s": 3.0, "reason": "ped 4 needs 10.7 s, 4.1 s left"}
  ],
  "summary": {"peds": 41, "stranded": 0, "ped_wait_mean_s": 22.0,
              "veh_delay_mean_s": 18.2, "returned_green_s": 64.0}
}
```

- `source` is `sim` or `shadow`.
- Event kinds: `extension`, `cap_reached`, `early_return`, `phase_skipped`,
  `group_served`, `stranded`, `fallback`, `preemption`.
- Vehicle `pos_m` is distance to the stop line, negative before it.
- Logs for the viewer cover a chosen window of a few minutes, not a whole
  simulated hour.

## Results CSV

One row per run, with these columns in this order:

```
scenario, controller, profile, seed, peds, stranded, stranded_rate,
ped_wait_mean_s, ped_wait_p95_s, ped_wait_max_s, veh_delay_mean_s,
veh_queue_max, returned_green_s, cycles, cycles_extended, cycles_cap_hit,
ext_mean_s
```

## Changing the contract

A change needs both people to agree. Make it as a small pull request to
`main`, bump `schema_version` if the log changes, then both branches merge
`main` the same day. A dependency missing from `pyproject.toml` is a contract
change too.

`DECISIONS.md` is shared: add entries only at the end, start each with your
name, and keep both sides when merging.

## After both branches merge

The prototype works once these pass on `main`:

```
pytest
python -m crosswalk.experiments --quick
python -m crosswalk.report --results results/results.csv
python -m crosswalk.shadow --recording <id> --controller adaptive_A
# then open viewer/index.html and load a file from results/logs/
```

Merge order: `feat/engine` first (December 23). `feat/demo-data` then merges
`main`, swaps its stub controller for `get_controller(name)`, removes the skip
mark from `tests/test_integration.py`, and merges second. December 24 to 26 is
for fixing what the first joint run exposes: usually field names, units
(seconds against ticks, metres against pixels), zone or phase spellings, and
logs too large for the viewer.
