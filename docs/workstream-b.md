# Workstream B: data, viewer and demo

Owner: Andre. Branch: `feat/demo-data`. Target: December 23.

## Goal

This branch builds everything around the engine: the replay viewer, the
charts, the public-data loader, shadow mode and the camera demo. It contains no
controller and no simulator; those come from Workstream A
(`docs/workstream-a.md`). The working prototype exists only after both
branches merge.

```
git checkout main && git pull
git checkout -b feat/demo-data
git push -u origin feat/demo-data
```

**Branch is finished when:** `pytest` passes, the viewer plays
`fixtures/sample_log.json` offline,
`python -m crosswalk.report --results fixtures/sample_results.csv` writes every
chart, and shadow mode runs one SinD recording through the stub controller.

## Shared contract

See `docs/contract.md`. Do not change any file it lists on this branch.

Design is in `docs/plan.md`, sections Real-data check, Vision pipeline, and
Demo and deliverables. If the plan and this file disagree, settle it with
Aymen before building.

## Tasks in order

Everything is built against `fixtures/` and a stub controller. Run and show
each done-when check before starting the next task.

| Task | Date | Build | Done when |
| --- | --- | --- | --- |
| 0 Contract commit | Dec 18, with Aymen, on `main` | The seven shared contract files; README table and `CODEOWNERS` updated for `schemas/`, `fixtures/` and `report.py`. Also start the SinD download and read its usage terms | `pytest` runs; `fixtures/sample_log.json` validates against the schema; both people have pulled `main` |
| 1 Replay viewer | Dec 19 to 20 | One static `viewer/index.html`: top-down crosswalk, pedestrians coloured by kind, vehicles, signal heads, countdown, event captions, running summary; play, pause, scrub, speed; load a log by file picker | Plays `fixtures/sample_log.json` start to finish with no network; a log that breaks the schema shows a readable error |
| 2 Report | Dec 20 | `report.py`: headline chart (stranded rate against vehicle delay), per-scenario bars, timing-profile comparison, sensitivity charts when sweep rows exist | Runs on `fixtures/sample_results.csv` and writes every chart to `results/` |
| 3 Public-data loader | Dec 21 to 22 | `data/sind.py`: one recording becomes a stream of `Observation` objects plus the recorded signal phases, saved under `data/tracks/`; crosswalk geometry per recording in `config/sites/`; an observations table (speeds, stranded, late entries, empty-phase seconds) | One recording loads; ten crossings checked by hand (distance over time) match computed speeds |
| 4 Shadow mode | Dec 22 | `shadow.py`: run any `Controller` over a recording; write an event log with `source: shadow` and a shadow summary CSV. Use `tests/stubs/stub_controller.py`, a fixed-timing stand-in | The shadow log validates against the schema and plays in the viewer |
| 5 Camera demo | Dec 23 | `vision/`: YOLO26 tracking on one public clip, rendered as an annotated video showing each person's speed and whether they will make it | Annotated clip renders and frames per second is recorded. Cut this task first if late |

If SinD cannot be used, load the Waterloo and Purdue crosswalk sets for speeds
only and note in `DECISIONS.md` that shadow mode has no real signal data.

## Files

| Owned by this branch | Never edited on this branch |
| --- | --- |
| `viewer/` | The seven shared contract files |
| `src/crosswalk/data/` | `src/crosswalk/controller/` |
| `src/crosswalk/shadow.py`, `src/crosswalk/report.py` | `src/crosswalk/sim/` |
| `src/crosswalk/vision/`, `config/sites/` | `src/crosswalk/experiments.py`, `src/crosswalk/fix_report.py` |
| `tests/data/`, `tests/report/`, `tests/stubs/` | `config/scenarios.yaml`, `config/events.yaml` |
| `progress/andre.md` | `progress/aymen.md` |

Downloaded datasets and video stay in `data/`, which is git-ignored.

## Merging

This branch merges second.

1. Review Aymen's pull request for one thing: that no contract file changed.
2. After it merges, run `git merge main` on `feat/demo-data`.
3. In `shadow.py`, replace the stub with
   `from crosswalk.controller import get_controller`. Remove the skip mark
   from `tests/test_integration.py`.
4. Run the post-merge checks in `docs/contract.md`. Fix what fails, then open
   the pull request.

After that, pick the three replays for the demo (slow walker gets extra time,
empty crossing returns time, event surge) and show the result at the
December 27 team meeting.

## Kickoff prompt for Claude

Paste at the start of every session on this branch, changing only the task line.

```
You are working on branch feat/demo-data of buldak-safe-crossing.
Read CLAUDE.md, docs/plan.md, docs/contract.md, docs/workstream-b.md,
progress/andre.md and DECISIONS.md before writing anything.

You own: viewer/, src/crosswalk/data/, src/crosswalk/shadow.py,
src/crosswalk/report.py, src/crosswalk/vision/, config/sites/,
tests/data/, tests/report/, tests/stubs/, progress/andre.md.
Do not edit any other path. Do not change any file listed in
docs/contract.md; if one needs to change, stop and tell me what and why.

The controllers and simulator do not exist on this branch. Build and
test only against fixtures/ and tests/stubs/stub_controller.py.

Today's task: Task <n>, <name>, from docs/workstream-b.md.
Run pytest after every change.
Never invent data: charts come from a CSV file, observations from a
dataset file.
When the done-when check passes, paste its output, update
progress/andre.md, append any decision to the end of DECISIONS.md
under the name Andre, and commit.
If a check fails twice, stop and give me two options.
```
