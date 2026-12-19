# Workstream A: controller and simulator

Owner: Aymen. Branch: `feat/engine`. Target: December 23.

## Goal

This branch builds the engine: the five signal controllers, the simulator, the
experiment runner that writes results and event logs, and the fix report for
the city. It has no viewer, no charts and no real data; those come from
Workstream B (`docs/workstream-b.md`). The working prototype exists only after
both branches merge.

```
git checkout main && git pull
git checkout -b feat/engine
git push -u origin feat/engine
```

**Branch is finished when:** `pytest` passes, and
`python -m crosswalk.experiments --quick` writes `results/results.csv` plus one
event log per scenario that validates against the shared schema.

## Shared contract

See `docs/contract.md`. Do not change any file it lists on this branch.

Design, rules and parameter defaults are in `docs/plan.md`, sections Signal
control logic and Simulation. If the plan and this file disagree, settle it
with Andre before building.

## Tasks in order

Run and show each done-when check before starting the next task.

| Task | Date | Build | Done when |
| --- | --- | --- | --- |
| 0 Contract commit (done) | Dec 18, with Andre, on `main` | The seven shared contract files; README table and `CODEOWNERS` updated for `schemas/`, `fixtures/` and `report.py` | `pytest` runs; `fixtures/sample_log.json` validates against the schema; both people have pulled `main` |
| 1 Baseline controllers | Dec 19 | `fixed` and `actuated` | Unit tests confirm phase order and durations per profile; a 20 m crossing gives 25.7 s (US), 27 s (KR), 35.6 s (KR_PROTECTED) of pedestrian time |
| 2 Camera-driven controllers | Dec 20 | `extend_only`, `adaptive_A`, `adaptive_B`, and `get_controller(name)` | Safety invariants pass on 1,000 random scenarios in a minimal test loop; with `detection_health` at 0, output equals `fixed` |
| 3 Simulator | Dec 21 | World, pedestrian types, vehicle queue, sensing noise | A lone 1.0 m/s walker crosses 20 m in 20 s; the same seed gives the same run twice |
| 4 Writers | Dec 22 | Event-log writer with a time window; results CSV writer | Every log validates against the schema; CSV columns match the contract exactly |
| 5 Experiments | Dec 22 | The seven core scenarios (quiet night, commute peak, senior zone at 12 m, senior zone at 30 m, school release, strip tourists, bad sensing) by five controllers by 30 seeds; a `--quick` mode with three scenarios (quiet night, senior zone 12 m and 30 m, so the fix report check can run on it) and three seeds. Event egress and emergency vehicle join in Task 7 |  Full run finishes in under 10 minutes; `--quick` in under 30 seconds |
| 6 Fix report | Dec 23 | `fix_report.py`: from the results CSV, rank each scenario by how often the extension cap was reached (`cycles_cap_hit / cycles`) and by stranded rate; write `results/fix_report.csv` with a suggested change and the reason for it (long crossing hitting the cap → refuge island or curb extensions; high slow-walker share → protection-zone timing) | Runs on the `--quick` results; senior zone at 30 m ranks above senior zone at 12 m, which ranks above quiet night; the thresholds are logged in `DECISIONS.md` |
| 7 Sweeps and events | Dec 23 | Sensitivity sweeps for `ext_max_s`, `group_size`, `hold_max_s`; event profile; emergency preemption | Sweep rows appear in the results CSV with the swept value in the `scenario` name. Cut this task first if late |

## Files

| Owned by this branch | Never edited on this branch |
| --- | --- |
| `src/crosswalk/controller/` | The seven shared contract files |
| `src/crosswalk/sim/` | `viewer/` |
| `src/crosswalk/experiments.py`, `src/crosswalk/fix_report.py` | `src/crosswalk/data/` |
| `config/scenarios.yaml`, `config/events.yaml` | `src/crosswalk/shadow.py`, `src/crosswalk/report.py` |
| `tests/controller/`, `tests/sim/` | `src/crosswalk/vision/`, `config/sites/` |
| `progress/aymen.md` | `progress/andre.md` |

## Merging

Workstream B merged into `main` first, on December 18, because it was finished
(it runs on the stub controller). Branch `feat/engine` from that `main`, so the
viewer and report are available locally from day one. Merge `main` into
`feat/engine` every morning (merge, not rebase). When the branch is finished,
run `pytest` and `python -m crosswalk.experiments --quick` and open a pull
request; the only review question is whether a contract file changed. After it
merges, a small follow-up swaps the stub for `get_controller(name)`, removes
the skip mark from `tests/test_integration.py` and reruns shadow mode. The
post-merge checks are in `docs/contract.md`.

The Korean team meets on December 23 (Korea time), the evening of December 22
in Las Vegas. Tell them the first experiment charts arrive December 23 to 24.

## Kickoff prompt for Claude

Paste at the start of every session on this branch, changing only the task line.

```
You are working on branch feat/engine of buldak-safe-crossing.
Read CLAUDE.md, docs/plan.md, docs/contract.md, docs/workstream-a.md,
progress/aymen.md and DECISIONS.md before writing anything.

You own: src/crosswalk/controller/, src/crosswalk/sim/,
src/crosswalk/experiments.py, src/crosswalk/fix_report.py,
config/scenarios.yaml, config/events.yaml, tests/controller/,
tests/sim/, progress/aymen.md.
Do not edit any other path. Do not change any file listed in
docs/contract.md; if one needs to change, stop and tell me what and why.

Today's task: Task <n>, <name>, from docs/workstream-a.md.
Write tests first. Run pytest after every change.
Never invent results: every number comes from a run.
When the done-when check passes, paste its output, update
progress/aymen.md, append any decision to the end of DECISIONS.md
under the name Aymen, and commit.
If a check fails twice, stop and give me two options.
```
